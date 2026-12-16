/**
 * The search page. Results come in three groups, in this order: the guide (with installation,
 * publications and about), developer pages, release notes. In each group, title matches come
 * before matches in the text. Developer pages are the Developers sidebar of _data/nav.yml, which
 * the page embeds as #search-developer-pages; release notes are every address under /releases/.
 * Indexed text is only ever inserted as text nodes, and only same-origin links are made.
 */

const BASE_URL = document.documentElement.getAttribute('data-baseurl') || '';

// Global search data
let searchData = [];

/**
 * Get search query from URL parameters
 * @returns {string} The search query from URL, or empty string
 */
function getSearchQuery() {
  const urlParams = new URLSearchParams(window.location.search);
  return urlParams.get('q') || '';
}

/**
 * Escape special regex characters in search query
 * @param {string} text - The text to escape
 * @returns {string} Escaped text safe for regex
 */
function escapeRegex(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/**
 * Highlight matching text in search results
 * @param {string} text - The text to highlight
 * @param {string} query - The search query
 * @returns {DocumentFragment} Text nodes with highlighted matches
 */
function highlightText(text, query) {
  const fragment = document.createDocumentFragment();
  if (!query || !text) {
    fragment.append(document.createTextNode(text || ''));
    return fragment;
  }

  // Split on literal matches; indexed content must never be parsed as HTML.
  const regex = new RegExp(`(${escapeRegex(query)})`, 'gi');
  text.split(regex).forEach((part, index) => {
    if (index % 2 === 1) {
      const mark = document.createElement('mark');
      mark.textContent = part;
      fragment.append(mark);
    } else {
      fragment.append(document.createTextNode(part));
    }
  });
  return fragment;
}

const GROUPS = ['Guide', 'For developers', 'Release notes'];

function developerPages() {
  try {
    return JSON.parse(document.getElementById('search-developer-pages').textContent);
  } catch {
    return [];
  }
}

/**
 * The group of an indexed address: 0 guide, 1 developers, 2 release notes.
 * @param {string} url - The indexed address, with or without the site base
 * @param {string[]} developers - Developer page paths, without the base
 */
function groupOf(url, developers) {
  let path = url;
  if (BASE_URL && path.startsWith(BASE_URL + '/')) path = path.slice(BASE_URL.length);
  if (path.startsWith('/releases/')) return 2;
  if (developers.some(d => path === d || path.startsWith(d))) return 1;
  return 0;
}

/**
 * Perform search on loaded data
 * @param {string} query - The search query
 */
function performSearch(query) {
  if (!query.trim()) {
    displayNoResults();
    return;
  }

  const lowerQuery = query.toLowerCase();
  const developers = developerPages();
  const results = [];
  searchData.forEach((item, index) => {
    const titleMatch = item.title.toLowerCase().includes(lowerQuery);
    const contentMatch = item.content.toLowerCase().includes(lowerQuery);
    if (titleMatch || contentMatch) {
      results.push({ item, index, group: groupOf(item.url, developers), rank: titleMatch ? 0 : 1 });
    }
  });
  results.sort((a, b) => a.group - b.group || a.rank - b.rank || a.index - b.index);

  displayResults(results.map(r => Object.assign({}, r.item, { group: r.group })), query);
}

/**
 * Display search results
 * @param {Array} results - Array of search result objects
 * @param {string} query - The search query
 */
function displayResults(results, query) {
  const statsElement = document.getElementById('search-stats');
  const resultsList = document.getElementById('search-results-list');
  const noResults = document.getElementById('no-results');

  if (results.length === 0) {
    displayNoResults();
    return;
  }

  const resultText = results.length === 1 ? 'result' : 'results';
  const stats = document.createElement('p');
  const count = document.createElement('strong');
  count.textContent = results.length;
  const searchTerm = document.createElement('em');
  searchTerm.textContent = query;
  stats.append('Found ', count, ` ${resultText} for "`, searchTerm, '"');
  statsElement.replaceChildren(stats);

  const items = [];
  let lastGroup = -1;
  results.forEach(result => {
    if (result.group !== lastGroup) {
      lastGroup = result.group;
      const groupHeading = document.createElement('h2');
      groupHeading.className = 'search-results-group';
      groupHeading.textContent = GROUPS[result.group];
      items.push(groupHeading);
    }
    const item = document.createElement('div');
    item.className = 'search-result-item';
    const heading = document.createElement('h3');
    const link = document.createElement('a');
    link.className = 'search-result-link';
    link.append(highlightText(result.title, query));

    // Prefix the site base URL (empty for local preview, /TI-Toolbox on GitHub Pages).
    let resultUrl = result.url;
    if (!resultUrl.startsWith('http') && !resultUrl.startsWith(BASE_URL)) {
      resultUrl = BASE_URL + resultUrl;
    }
    // DOM attributes prevent quote injection; reject executable URL schemes as well.
    try {
      const parsedUrl = new URL(resultUrl, window.location.href);
      if ((parsedUrl.protocol === 'http:' || parsedUrl.protocol === 'https:') &&
          parsedUrl.origin === window.location.origin) {
        // Use the validated URL, not DOM-derived text, and keep indexed navigation
        // on this documentation origin even if the index or base attribute is altered.
        link.href = parsedUrl.href;
      }
    } catch {
      // Keep a malformed indexed URL's title readable without creating a broken link.
    }
    heading.append(link);

    const contentPreview = result.content.substring(0, 250);
    const content = document.createElement('p');
    content.className = 'search-result-content';
    content.append(highlightText(contentPreview, query));
    if (contentPreview.length === 250) content.append('...');
    item.append(heading, content);
    items.push(item);
  });
  resultsList.replaceChildren(...items);
  noResults.style.display = 'none';
}

/**
 * Display no results message
 */
function displayNoResults() {
  const statsElement = document.getElementById('search-stats');
  const resultsList = document.getElementById('search-results-list');
  const noResults = document.getElementById('no-results');

  statsElement.replaceChildren();
  resultsList.replaceChildren();
  noResults.style.display = 'block';
}

/**
 * Navigate to search page with query
 * @param {string} query - The search query
 */
function navigateToSearch(query) {
  if (query) {
    const destination = new URL('/search/', window.location.origin);
    destination.pathname = `${BASE_URL}/search/`;
    destination.searchParams.set('q', query);
    window.location.href = destination.href;
  }
}

/**
 * Initialize search page
 */
function initSearchPage() {
  const searchQueryInput = document.getElementById('search-query');
  const searchSubmitButton = document.getElementById('search-submit-button');

  if (!searchQueryInput || !searchSubmitButton) {
    console.error('Search page elements not found');
    return;
  }

  // Load search data
  fetch(`${BASE_URL}/search/search.json`)
    .then(response => {
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      return response.json();
    })
    .then(data => {
      searchData = data;
      const query = getSearchQuery();
      if (query) {
        searchQueryInput.value = query;
        performSearch(query);
      }
    })
    .catch(error => {
      console.error('Error loading search data:', error);
      displayNoResults();
    });

  // Event listeners
  searchSubmitButton.addEventListener('click', function() {
    const query = searchQueryInput.value.trim();
    navigateToSearch(query);
  });

  searchQueryInput.addEventListener('keypress', function(e) {
    if (e.key === 'Enter') {
      const query = this.value.trim();
      navigateToSearch(query);
    }
  });

  // Focus on input for better UX
  searchQueryInput.focus();
}

// Initialize when DOM is ready
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initSearchPage);
} else {
  initSearchPage();
}
