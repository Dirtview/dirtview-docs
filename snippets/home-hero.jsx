/*
  Home page hero: a big title, a subtitle, and a search box under them.

  The search box here doesn't run its own search. It opens the site's normal
  search (the same one in the bar at the top of every other page), so results
  and Ctrl K behave exactly the same. style.css hides the top bar and the usual
  page title on any page that shows this hero, so there's only one of each.
*/

export const HomeHero = ({ title, subtitle, placeholder }) => {
  const openSearch = () => {
    const target =
      document.getElementById("search-bar-entry") ||
      document.getElementById("search-bar-entry-mobile");
    if (target) target.click();
  };

  return (
    <div className="dv-home-hero not-prose">
      <h1 className="dv-home-hero-title">{title}</h1>
      <p className="dv-home-hero-subtitle">{subtitle}</p>
      <button
        type="button"
        className="dv-home-hero-search"
        aria-label={placeholder}
        onClick={openSearch}
      >
        <svg
          className="dv-home-hero-search-icon"
          width="20"
          height="20"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" />
        </svg>
        <span>{placeholder}</span>
      </button>
    </div>
  );
};
