/**
 * The flat forge accent shared by the brand's cards: a top rule that ignites
 * left-to-right and a faceted corner notch that brightens, both driven by a
 * `group` hover on the parent. Lifted from struoware-site so Compass cards
 * read as part of the same system.
 */
export function ForgeCardAccent() {
  return (
    <>
      {/* Top rule that ignites left-to-right on hover. */}
      <span
        aria-hidden
        className="absolute inset-x-0 top-0 h-[2px] origin-left scale-x-0 bg-accent transition-transform duration-300 ease-forge group-hover:scale-x-100"
      />
      {/* Faceted corner notch, brightens on hover. */}
      <span
        aria-hidden
        className="absolute right-0 top-0 h-4 w-4 bg-border transition-colors duration-200 group-hover:bg-accent"
        style={{ clipPath: "polygon(100% 0, 100% 100%, 0 0)" }}
      />
    </>
  );
}
