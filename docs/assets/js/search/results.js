/**
 * The search page. A page is found when it has every word of the query; where no page has them
 * all, those with the most of them are shown. A word matches from its start, so "electrode"
 * finds "electrodes". Results come in three groups, in this order: the guide (with installation,
 * publications and about), developer pages, release notes. Inside a group a word in the title
 * counts most, then one in a heading, then the text. A result opens the section that answers.
 * Developer pages are the Developers sidebar of _data/nav.yml, which the page embeds as
 * #search-developer-pages; release notes are every address under /releases/.
 * Indexed text is only ever inserted as text nodes, and only same-origin links are made.
 */

const BASE_URL = document.documentElement.getAttribute('data-baseurl') || '';
const GROUPS = ['Guide', 'For developers', 'Release notes'];
const SNIPPET = 220; // characters

// They say nothing about what is looked for, unless the query is made of nothing else.
const SMALL_WORDS = new Set(
  'a an and are can do does for from how i in is it my of on or the to what when where which why with'.split(' ')
);

// tests/build_search_index.py writes it: title, url, content above the first heading, sections.
let searchData = [];

function escapeRegex(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/** The words of a query, lower case and without the punctuation around them. */
function wordsOf(query) {
  const words = query
    .toLowerCase()
    .split(/[\s-]+/)
    .map(word => word.replace(/^["'(]+|["'),.:;!?]+$/g, ''))
    .filter(Boolean);
  const telling = words.filter(word => !SMALL_WORDS.has(word));
  return telling.length ? telling : words;
}

/**
 * The expression that finds one word, from its start to its end: singular and plural alike.
 * @param {boolean} anywhere - Also find it in the middle of a word, as in SimulationConfig
 */
function wordPattern(word, anywhere) {
  const stem = word.length > 3 && /[^s]s$/.test(word) ? word.slice(0, -1) : word;
  return (anywhere ? '' : '(?<![\\p{L}\\p{N}])') + escapeRegex(stem) + '[\\p{L}\\p{N}]*';
}

/** The query as it was typed; a space and a hyphen are the same: "ex search" is "Ex-search". */
function phrasePattern(query) {
  return query.trim().split(/[\s-]+/).map(escapeRegex).join('[\\s-]+');
}

/** Everything of the query that is marked in a result: the whole of it first, then its words. */
function markPattern(query) {
  const words = wordsOf(query);
  const parts = words.map(word => wordPattern(word, false));
  if (words.length > 1) parts.unshift(phrasePattern(query));
  return new RegExp(`(${parts.join('|')})`, 'giu');
}

/**
 * @param {string} text - Indexed text; it must never be parsed as HTML
 * @returns {DocumentFragment} Text nodes, with the words of the query in <mark>
 */
function highlightText(text, query) {
  const fragment = document.createDocumentFragment();
  text.split(markPattern(query)).forEach((part, index) => {
    if (index % 2 === 0) {
      fragment.append(document.createTextNode(part));
      return;
    }
    const mark = document.createElement('mark');
    mark.textContent = part;
    fragment.append(mark);
  });
  return fragment;
}

/** The part of a text around its first match, cut between words. */
function snippet(text, query) {
  if (text.length <= SNIPPET) return text;
  const first = Math.max(0, text.search(markPattern(query)));
  let start = Math.max(0, Math.min(first - 60, text.length - SNIPPET));
  if (start) start = Math.min(first, text.indexOf(' ', start) + 1);
  let end = start + SNIPPET;
  if (end < text.length) {
    const space = text.lastIndexOf(' ', end);
    if (space > end - 30) end = space;
  }
  return (start ? '… ' : '') + text.slice(start, end) + (end < text.length ? ' …' : '');
}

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
 * How well a page answers, and which of its sections does it best.
 * @returns {{found: number, score: number, section: object}} found: how many words it has
 */
function rate(item, words, phrase) {
  const count = (text, pattern) => (text.match(pattern) || []).length;
  const sections = [{ id: '', title: '', content: item.content }, ...(item.sections || [])];
  const merits = sections.map(() => 0);
  let [found, score, inTitle] = [0, 0, 0];
  for (const word of words) {
    const title = count(item.title, word);
    let [heading, text] = [0, 0];
    sections.forEach((section, i) => {
      const [h, t] = [count(section.title, word), count(section.content, word)];
      heading += h;
      text += t;
      merits[i] += (h ? 6 : 0) + (t ? 2 : 0) + Math.min(1, t / 10);
    });
    if (title) inTitle++;
    if (title || heading || text) found++;
    score += (title ? 12 : 0) + (heading ? 5 : 0) + Math.min(4, Math.log2(1 + text));
  }
  sections.forEach((section, i) => {
    if (count(section.title, phrase)) merits[i] += 8;
    else if (count(section.content, phrase)) merits[i] += 3;
  });
  if (count(item.title, phrase)) score += item.title.replace(phrase, '').trim() ? 10 : 20;
  // A page that is about the query opens at its top.
  const best = inTitle === words.length ? 0 : merits.indexOf(Math.max(...merits));
  return { found, score, section: sections[best] };
}

function performSearch(query) {
  const words = wordsOf(query);
  if (!words.length) {
    displayNoResults();
    return;
  }
  const developers = developerPages();
  const phrase = new RegExp(phrasePattern(query), 'iu');
  const search = anywhere => {
    const patterns = words.map(word => new RegExp(wordPattern(word, anywhere), 'giu'));
    return searchData
      .map((item, index) => ({ item, index, ...rate(item, patterns, phrase) }))
      .filter(result => result.found);
  };
  const whole = list => list.filter(result => result.found === words.length);

  let results = search(false);
  if (!whole(results).length) results = search(true);
  const complete = whole(results).length > 0;
  if (complete) results = whole(results);
  results.forEach(result => (result.group = groupOf(result.item.url, developers)));
  results.sort((a, b) => b.found - a.found || a.group - b.group || b.score - a.score || a.index - b.index);
  if (!complete) results = results.filter(result => result.found === results[0].found);

  displayResults(
    results.map(({ item, group, section }) => ({
      title: item.title,
      url: item.url,
      content: section.content || item.content || item.sections?.[0]?.content || '',
      section: section.title,
      anchor: section.id,
      group,
    })),
    query,
    complete
  );
}

/** The address of a result on this site, or '' when the index holds anything else. */
function addressOf(result) {
  // Prefix the site base URL (empty for local preview, /TI-Toolbox on GitHub Pages).
  let url = result.url;
  if (!url.startsWith('http') && !url.startsWith(BASE_URL)) url = BASE_URL + url;
  try {
    const parsed = new URL(url, window.location.href);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return '';
    if (parsed.origin !== window.location.origin) return '';
    if (result.anchor) parsed.hash = result.anchor;
    return parsed.href;
  } catch {
    return ''; // the title stays readable without a link
  }
}

/**
 * @param {Array} results - In the order in which they are shown
 * @param {string} query - As it was typed
 * @param {boolean} complete - Whether the results have every word of the query
 */
function displayResults(results, query, complete = true) {
  if (results.length === 0) {
    displayNoResults();
    return;
  }

  const stats = document.createElement('p');
  const count = document.createElement('strong');
  count.textContent = results.length;
  const term = document.createElement('em');
  term.textContent = query;
  stats.append('Found ', count, ` ${results.length === 1 ? 'result' : 'results'} for "`, term, '"');
  if (!complete) stats.append(', each with some of the words. No page has them all.');
  document.getElementById('search-stats').replaceChildren(stats);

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
    const link = document.createElement('a');
    link.className = 'search-result-link';
    link.append(highlightText(result.title, query));
    if (result.section) {
      const section = document.createElement('span');
      section.className = 'search-result-section';
      section.append(highlightText(result.section, query));
      link.append(' ', section);
    }
    // The validated URL as a property, so that neither the index nor the base can add to the page.
    const address = addressOf(result);
    if (address) link.href = address;

    const heading = document.createElement('h3');
    heading.append(link);
    const content = document.createElement('p');
    content.className = 'search-result-content';
    content.append(highlightText(snippet(result.content, query), query));
    const item = document.createElement('div');
    item.className = 'search-result-item';
    item.append(heading, content);
    items.push(item);
  });
  document.getElementById('search-results-list').replaceChildren(...items);
  document.getElementById('no-results').style.display = 'none';
}

function displayNoResults() {
  document.getElementById('search-stats').replaceChildren();
  document.getElementById('search-results-list').replaceChildren();
  document.getElementById('no-results').style.display = 'block';
}

function initSearchPage() {
  const input = document.getElementById('search-query');
  const button = document.getElementById('search-submit-button');
  if (!input || !button) {
    console.error('Search page elements not found');
    return;
  }

  /** Show what the box holds, and keep it in the address, for a reload, Back or a shared link. */
  const search = () => {
    const query = input.value.trim();
    window.history.replaceState(null, '', query ? `?q=${encodeURIComponent(query)}` : window.location.pathname);
    performSearch(query);
    if (!query) document.getElementById('no-results').style.display = 'none';
  };

  fetch(`${BASE_URL}/search/search.json`)
    .then(response => {
      if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`);
      return response.json();
    })
    .then(data => {
      searchData = data;
      const query = new URLSearchParams(window.location.search).get('q') || input.value;
      if (query) {
        input.value = query;
        performSearch(query);
      }
      input.addEventListener('input', search);
      button.addEventListener('click', search);
    })
    .catch(error => {
      console.error('Error loading search data:', error);
      displayNoResults();
    });

  input.focus();
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initSearchPage);
} else {
  initSearchPage();
}
