<script context="module" lang="ts">
  import drawingGuides from "$lib/icons/drawing-guides.json";

  const icons = import.meta.glob<string>(
    "/static/assets/icons/scribbles/*.svg",
    { eager: true, query: "?raw", import: "default" },
  );
  const guidesByName = drawingGuides as Record<
    string,
    { d: string; width: number }[]
  >;
</script>

<script lang="ts">
  import { onMount } from "svelte";

  export let src: string;
  export let enabled = false;

  type Point = { x: number; y: number };
  type Stroke = {
    path: SVGPathElement;
    length: number;
    start: number;
    begin: Point;
    end: Point;
  };

  // The shaft and both arms fold into the three sides of a small pen nib.
  const low = 224 / 3;
  const high = 544 / 3;
  const top = 608 / 3;
  const bottom = 928 / 3;
  const arrow: Point[][] = [
    [{ x: low, y: bottom }, { x: high, y: top }],
    [{ x: low, y: top }, { x: high, y: top }],
    [{ x: high, y: top }, { x: high, y: bottom }],
  ];
  const name = src.split("/").pop()?.replace(".svg", "") ?? "";
  const guides = guidesByName[name] ?? [];
  const artworkPaths = [
    ...(icons[`/static${src}`] ?? "").matchAll(/\bd="([^"]+)"/g),
  ].map((match) => match[1]);

  function line(points: Point[]) {
    return `M${points[0].x},${points[0].y}L${points[1].x},${points[1].y}`;
  }

  function mix(a: Point, b: Point, amount: number): Point {
    return {
      x: a.x + (b.x - a.x) * amount,
      y: a.y + (b.y - a.y) * amount,
    };
  }

  let element: SVGSVGElement;
  let artwork: SVGGElement;
  let pen: SVGGElement;
  let mask: SVGMaskElement;
  let penPaths: SVGPathElement[] = [];
  let guidePaths: SVGPathElement[] = [];
  let updateEnabled: ((value: boolean) => void) | undefined;

  $: updateEnabled?.(enabled);

  onMount(() => {
    const card = element.closest("a");
    if (!card || !guidePaths.length) return;

    const maskId = `pen-${crypto.randomUUID()}`;
    mask.id = maskId;
    let totalLength = 0;
    let previousEnd: Point | undefined;
    const strokes: Stroke[] = guidePaths.map((path) => {
      const length = path.getTotalLength();
      const begin = path.getPointAtLength(0);
      const end = path.getPointAtLength(length);
      // A brief pen lift joins separate marks without drawing between them.
      if (previousEnd) {
        totalLength += Math.hypot(
          begin.x - previousEnd.x,
          begin.y - previousEnd.y,
        ) * 0.2;
      }
      const stroke = { path, length, start: totalLength, begin, end };
      totalLength += length;
      previousEnd = end;
      path.style.strokeDasharray = `${length} ${length}`;
      return stroke;
    });
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const initialColor = getComputedStyle(element).color.match(/\d+/g)
      ?.slice(0, 3).map(Number) ?? [163, 163, 163];
    let phase = 0;
    let target = 0;
    let frame = 0;
    let lastTime = 0;
    let animationEnabled = enabled;

    function render() {
      const drawing = Math.max(0, Math.min(1, (phase - 0.18) / 0.78));
      const distance = drawing * totalLength;
      let tip: Point = strokes[0].begin;
      let direction: Point = strokes[0].path.getPointAtLength(3);

      for (let i = 0; i < strokes.length; i++) {
        const stroke = strokes[i];
        const drawn = Math.max(0, Math.min(stroke.length, distance - stroke.start));
        stroke.path.style.strokeDashoffset = `${stroke.length - drawn}`;
        stroke.path.style.visibility = drawn > 0 ? "visible" : "hidden";
      }

      for (let i = 0; i < strokes.length; i++) {
        const stroke = strokes[i];
        if (distance < stroke.start && i > 0) {
          const previous = strokes[i - 1];
          const liftStart = previous.start + previous.length;
          tip = mix(
            previous.end,
            stroke.begin,
            (distance - liftStart) / (stroke.start - liftStart),
          );
          direction = stroke.begin;
          break;
        }
        if (distance <= stroke.start + stroke.length) {
          const local = Math.max(0, distance - stroke.start);
          tip = stroke.path.getPointAtLength(local);
          direction = stroke.path.getPointAtLength(Math.min(local + 3, stroke.length));
          if (local + 3 > stroke.length) {
            const behind = stroke.path.getPointAtLength(Math.max(0, local - 3));
            direction = { x: tip.x + tip.x - behind.x, y: tip.y + tip.y - behind.y };
          }
          break;
        }
      }

      const angle = Math.atan2(direction.y - tip.y, direction.x - tip.x);
      const dx = Math.cos(angle);
      const dy = Math.sin(angle);
      const size = Math.min(1, (1 - phase) / 0.04);
      const base = { x: tip.x - dx * 32 * size, y: tip.y - dy * 32 * size };
      const left = { x: base.x - dy * 12 * size, y: base.y + dx * 12 * size };
      const right = { x: base.x + dy * 12 * size, y: base.y - dx * 12 * size };
      const nib = [[left, right], [left, tip], [right, tip]];
      const fold = Math.min(1, phase / 0.18);
      const easedFold = fold * fold * (3 - 2 * fold);
      penPaths.forEach((path, i) => {
        path.setAttribute("d", line(arrow[i].map(
          (point, j) => mix(point, nib[i][j], easedFold),
        )));
      });
      pen.style.strokeWidth = `${(64 / 3) * (1 - easedFold) + 8 * easedFold * size}`;
      pen.style.stroke = `rgb(${initialColor.map(
        (channel) => Math.round(channel + (23 - channel) * easedFold),
      ).join(",")})`;
      pen.style.visibility = phase === 1 ? "hidden" : "visible";
      artwork.style.visibility = drawing > 0 ? "visible" : "hidden";
      // The finished drawing is the exact SVG, including any tiny stray ink.
      if (phase === 1) artwork.removeAttribute("mask");
      else artwork.setAttribute("mask", `url(#${maskId})`);
    }

    function advance(time: number) {
      const duration = target ? 320 : 160;
      phase = Math.max(0, Math.min(1,
        phase + (target ? 1 : -1) * (time - lastTime) / duration,
      ));
      lastTime = time;
      render();
      frame = phase === target ? 0 : requestAnimationFrame(advance);
    }

    function update() {
      target = animationEnabled && card!.matches(":hover, :focus-visible") ? 1 : 0;
      if (!animationEnabled || motion.matches) {
        cancelAnimationFrame(frame);
        frame = 0;
        phase = target;
        render();
      } else if (!frame && phase !== target) {
        lastTime = performance.now();
        frame = requestAnimationFrame(advance);
      }
    }

    updateEnabled = (value) => {
      animationEnabled = value;
      update();
    };

    for (const event of ["mouseenter", "mouseleave", "focus", "blur"]) {
      card.addEventListener(event, update);
    }
    motion.addEventListener("change", update);
    render();
    update();

    return () => {
      updateEnabled = undefined;
      cancelAnimationFrame(frame);
      for (const event of ["mouseenter", "mouseleave", "focus", "blur"]) {
        card.removeEventListener(event, update);
      }
      motion.removeEventListener("change", update);
    };
  });
</script>

<svg
  bind:this={element}
  class="drawing-icon"
  width="32"
  height="32"
  viewBox="0 0 512 512"
  aria-hidden="true"
>
  <defs>
    <mask bind:this={mask} maskUnits="userSpaceOnUse" x="0" y="0" width="512" height="512">
      {#each guides as guide, i}
        <path
          bind:this={guidePaths[i]}
          d={guide.d}
          fill="none"
          stroke="white"
          stroke-width={guide.width}
          stroke-linecap="round"
          stroke-linejoin="round"
          visibility="hidden"
        />
      {/each}
    </mask>
  </defs>
  <g bind:this={artwork} class="drawn-icon" visibility="hidden">
    {#each artworkPaths as d}
      <path {d} fill="#171717" />
    {/each}
  </g>
  <g
    bind:this={pen}
    class="drawing-pen"
    fill="none"
    stroke="currentColor"
    stroke-width={64 / 3}
    stroke-linecap="round"
    stroke-linejoin="round"
  >
    {#each arrow as points, i}
      <path bind:this={penPaths[i]} d={line(points)} />
    {/each}
  </g>
</svg>

<style>
  .drawing-icon {
    display: block;
    width: 2rem;
    height: 2rem;
    overflow: visible;
  }
</style>
