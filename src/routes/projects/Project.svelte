<script lang="ts">
  import Markdown from "$lib/components/Markdown.svelte";

  type Project = {
    title: string;
    link: string;
    content: string;
    image_before: string;
    image_after: string;
    image_border?: boolean;
    highlight: boolean;
  };

  export let data: Project;

  let hovered = false;
  // Treat image_after as an MP4 if it ends with .mp4; otherwise fall back to image hover swap.
  let is_video: boolean;
  $: is_video = /\.mp4($|\?)/.test(data.image_after ?? "");
  $: image_path = is_video
    ? `${data.image_before}`
    : hovered
      ? `${data.image_after}`
      : `${data.image_before}`;

  let video_el: HTMLVideoElement | null = null;

</script>

<!-- Description and image -->
<div
  role="group"
  class={data.highlight
    ? "block -mx-4 px-4 py-3 hover:bg-emerald-50 bg-mint transition-colors"
    : "block -mx-4 px-4 py-1 transition-colors"}
  on:mouseenter={() => {
    hovered = true;
    if (!is_video || !video_el) return;
    video_el.muted = true;
    video_el.playsInline = true;
    void video_el.play().catch(() => {});
  }}
  on:mouseleave={() => {
    hovered = false;
    if (is_video && video_el) {
      video_el.pause();
      try { video_el.currentTime = 0; } catch {}
    }
  }}
>
  <div class="project-row">
    <div class="project-media">
      <!-- Wrapper reserves layout via the IMG; VIDEO overlays and fades in on hover -->
      <div class="project-image">
        <img
          src="{image_path}"
          alt="{data.title} preview image"
            class:border={data.image_border}
            class="w-full block"
          />
        {#if is_video}
          <video
            bind:this={video_el}
            class="absolute inset-0 w-full h-full object-cover pointer-events-none"
            style="opacity: {hovered ? 1 : 0}; transition: opacity 160ms ease;"
            preload="metadata"
            muted
            loop
            playsinline
            aria-hidden="true"
            tabindex="-1"
            poster="{data.image_before}"
          >
            <source src="{data.image_after}" type="video/mp4" />
          </video>
        {/if}
      </div>
    </div>
    <div class="project-copy">
      <!-- Title -->
      <h3 class="type-body-large text-black font-semibold mb-2">
        <span class="mr-1">
          <a class="link-no-underline" href={data.link} target="_blank"
            >{data.title}</a
          >
        </span>
      </h3>
      <div class="project-meta text-sm">
        <Markdown
          source={data.content}
          plainFirstParagraphLinks
          buttonLastParagraphLinks
          openLinksInNewTab
        />
      </div>
    </div>
  </div>
</div>

<style lang="postcss">
  .project-row {
    display: flex;
    align-items: flex-start;
    column-gap: 0.75rem;
  }

  .project-copy {
    min-width: 0;
    flex: 1 1 0;
  }

  .project-copy h3 {
    margin-bottom: 0.35rem;
    line-height: 1.28;
  }

  .project-meta :global(.md-output) {
    line-height: 1.28;
  }

  .project-meta :global(.md-output p) {
    margin-bottom: 0.35rem;
  }

  .project-media {
    flex: 0 0 auto;
    width: clamp(3.5rem, 17vw, 6.25rem);
    margin-left: 0;
  }

  .project-image {
    position: relative;
    width: 100%;
  }

  @media (min-width: 600px) {
    .project-row {
      column-gap: 1.25rem;
    }

    .project-media {
      width: 8.75rem;
    }
  }

</style>
