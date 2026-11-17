"""Extract pen trajectories from 512px alpha renders of the scribble SVGs.

Usage: python3 scripts/generate-drawing-guides.py /path/to/png-renders
Requires numpy, scipy, and Pillow. The artwork remains the original SVG;
these centerlines only control its reveal mask and the moving pen tip.
"""

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt


def thin(ink):
    """Zhang–Suen thinning keeps the connected strokes one pixel wide."""
    image = np.pad(ink, 1).copy()
    while True:
        removed = 0
        for step in range(2):
            n = [
                image[:-2, 1:-1],
                image[:-2, 2:],
                image[1:-1, 2:],
                image[2:, 2:],
                image[2:, 1:-1],
                image[2:, :-2],
                image[1:-1, :-2],
                image[:-2, :-2],
            ]
            count = sum(p.astype(np.uint8) for p in n)
            changes = sum((~n[i] & n[(i + 1) % 8]) for i in range(8))
            if step == 0:
                blocked = (n[0] & n[2] & n[4]) | (n[2] & n[4] & n[6])
            else:
                blocked = (n[0] & n[2] & n[6]) | (n[0] & n[4] & n[6])
            erase = (
                image[1:-1, 1:-1]
                & (count >= 2)
                & (count <= 6)
                & (changes == 1)
                & ~blocked
            )
            removed += np.count_nonzero(erase)
            image[1:-1, 1:-1][erase] = False
        if not removed:
            return image[1:-1, 1:-1]


def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def simplify(points, tolerance=1.1):
    """Ramer–Douglas–Peucker removes pixel steps without smoothing the pen."""
    if len(points) <= 2:
        return points
    a, b = np.array(points[0]), np.array(points[-1])
    vectors = np.array(points[1:-1]) - a
    direction = b - a
    if np.dot(direction, direction) == 0:
        distances = np.linalg.norm(vectors, axis=1)
    else:
        projection = np.clip(
            vectors @ direction / np.dot(direction, direction), 0, 1
        )
        distances = np.linalg.norm(
            vectors - projection[:, None] * direction, axis=1
        )
    index = int(np.argmax(distances)) + 1
    if distances[index - 1] <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[: index + 1])[:-1] + simplify(points[index:])


def trajectories(skeleton):
    points = {(int(x), int(y)) for y, x in zip(*np.nonzero(skeleton))}
    graph = {}
    for x, y in sorted(points):
        neighbors = []
        for dx, dy in [
            (0, -1), (1, 0), (0, 1), (-1, 0),
            (1, -1), (1, 1), (-1, 1), (-1, -1),
        ]:
            point = (x + dx, y + dy)
            if point not in points:
                continue
            # A diagonal shortcut across a right angle makes spurious branches.
            if dx and dy and ((x + dx, y) in points or (x, y + dy) in points):
                continue
            neighbors.append(point)
        graph[(x, y)] = neighbors

    visited = set()
    chains = []

    def edge(a, b):
        return tuple(sorted((a, b)))

    def walk(start, following):
        chain = [start]
        previous, current = start, following
        visited.add(edge(previous, current))
        while True:
            chain.append(current)
            options = [n for n in graph[current] if n != previous]
            if len(graph[current]) != 2 or not options:
                break
            following = options[0]
            if edge(current, following) in visited:
                break
            visited.add(edge(current, following))
            previous, current = current, following
        chains.append(chain)

    for point, neighbors in graph.items():
        if len(neighbors) != 2:
            for neighbor in neighbors:
                if edge(point, neighbor) not in visited:
                    walk(point, neighbor)
    for point, neighbors in graph.items():
        for neighbor in neighbors:
            if edge(point, neighbor) not in visited:
                walk(point, neighbor)

    ends = {}
    for index, chain in enumerate(chains):
        for side, point in enumerate([chain[0], chain[-1]]):
            ends.setdefault(point, []).append((index, side))

    connections = {}
    for shared in ends.values():
        available = shared.copy()

        def tangent(end):
            index, side = end
            chain = chains[index] if side == 0 else chains[index][::-1]
            v = np.array(chain[min(6, len(chain) - 1)]) - chain[0]
            return v / max(np.linalg.norm(v), 1)

        while len(available) >= 2:
            pairs = [
                (float(tangent(a) @ tangent(b)), a, b)
                for i, a in enumerate(available)
                for b in available[i + 1 :]
                if a[0] != b[0]
            ]
            if not pairs:
                break
            _, a, b = min(pairs)
            connections[a], connections[b] = b, a
            available.remove(a)
            available.remove(b)

    consumed = set()
    strokes = []
    for index in range(len(chains)):
        if index in consumed:
            continue
        current = (index, 0)
        # Start at an unpaired end of this connected chain of strokes.
        seen = set()
        while current in connections and current not in seen:
            seen.add(current)
            following = connections[current]
            current = (following[0], 1 - following[1])
        stroke = []
        while current[0] not in consumed:
            index, side = current
            consumed.add(index)
            chain = chains[index] if side == 0 else chains[index][::-1]
            stroke.extend(chain if not stroke else chain[1:])
            exit_end = (index, 1 - side)
            if exit_end not in connections:
                break
            current = connections[exit_end]
        if length(stroke) >= 5:
            strokes.append(stroke)
    return strokes


def order(strokes):
    result = []
    pen = (181, 203)
    while strokes:
        longest = max(length(s) for s in strokes)
        candidates = [
            s for s in strokes if length(s) >= longest * (1 if not result else 0.35)
        ]
        stroke = min(
            candidates, key=lambda s: min(math.dist(pen, s[0]), math.dist(pen, s[-1]))
        )
        strokes.remove(stroke)
        if stroke[0] == stroke[-1]:
            loop = stroke[:-1]
            start = min(range(len(loop)), key=lambda i: math.dist(pen, loop[i]))
            stroke = loop[start:] + loop[:start] + [loop[start]]
        elif math.dist(pen, stroke[-1]) < math.dist(pen, stroke[0]):
            stroke = stroke[::-1]
        result.append(stroke)
        pen = stroke[-1]
    return result


root = Path(__file__).resolve().parent.parent
guides = {}
for file in sorted(Path(sys.argv[1]).glob("*.png")):
    image = Image.open(file).convert("RGBA")
    if image.size != (512, 512):
        raise ValueError(f"{file} must be a 512px render")
    ink = np.array(image)[:, :, 3] >= 96
    radius = distance_transform_edt(ink)
    strokes = order(trajectories(thin(ink)))
    paths = []
    coverage = Image.new("L", image.size)
    draw = ImageDraw.Draw(coverage)
    for stroke in strokes:
        width = max(8, math.ceil(max(radius[y, x] for x, y in stroke) * 2 + 4))
        points = simplify(stroke)
        d = "M" + " L".join(f"{x},{y}" for x, y in points)
        paths.append({"d": d, "width": width})
        draw.line(points, fill=255, width=width, joint="curve")
        for x, y in points:
            r = width / 2
            draw.ellipse((x - r, y - r, x + r, y + r), fill=255)
    covered = np.count_nonzero(ink & (np.array(coverage) > 0)) / np.count_nonzero(ink)
    print(f"{file.stem}: {len(paths)} strokes, {covered:.2%} ink covered")
    if covered < 0.99:
        raise ValueError(f"Drawing guide misses ink in {file}")
    guides[file.stem] = paths

output = root / "src/lib/icons/drawing-guides.json"
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(guides, separators=(",", ":")) + "\n")
