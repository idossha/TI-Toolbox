// Run: node --test docs/tests/search-results.test.mjs (uses desktop's installed jsdom).
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(new URL('../../desktop/package.json', import.meta.url));
const { JSDOM } = require('jsdom');
const source = readFileSync(new URL('../assets/js/search/results.js', import.meta.url), 'utf8');

async function search(t, query, data, base = '/TI-Toolbox') {
  const dom = new JSDOM(`<!doctype html><html><body>
    <input id="search-query"><button id="search-submit-button">Search</button>
    <div id="search-stats"></div><div id="search-results-list"></div>
    <div id="no-results" style="display:none">No results found</div>
  </body></html>`, {
    url: `https://example.test${base}/search/?q=${encodeURIComponent(query)}`,
    runScripts: 'outside-only',
  });
  t.after(() => dom.window.close());
  dom.window.document.documentElement.setAttribute('data-baseurl', base);
  dom.window.fetch = async () => ({ ok: true, json: async () => data });
  dom.window.eval(source);
  // Let DOMContentLoaded and the mocked fetch/json promises finish.
  await new Promise(resolve => setImmediate(resolve));
  return dom.window;
}

function assertOnlyTextMarkup(document) {
  const rendered = document.querySelector('#search-results-container') || document.body;
  assert.equal(rendered.querySelectorAll('img, svg, script, iframe').length, 0);
  for (const element of rendered.querySelectorAll('*')) {
    assert.equal(element.getAttributeNames().some(name => /^on/i.test(name)), false);
  }
}

test('markup-like URL query stays text in statistics and highlighted content', async t => {
  const query = '<img src=x onerror="alert(1)">';
  const window = await search(t, query, [{ title: 'A result', content: query, url: '/wiki/a/' }]);
  const doc = window.document;
  assert.equal(doc.querySelector('#search-stats em').textContent, query);
  assert.equal(doc.querySelector('.search-result-content mark').textContent, query);
  assertOnlyTextMarkup(doc);
});

test('indexed title and snippet markup stays literal, including unmatched text', async t => {
  const title = '<svg onload="alert(1)">Brain</svg>';
  const content = 'Brain <img src=x onerror="alert(1)"> & tissue';
  const window = await search(t, 'brain', [{ title, content, url: '/wiki/brain/' }]);
  const doc = window.document;
  assert.equal(doc.querySelector('.search-result-link').textContent, title);
  assert.equal(doc.querySelector('.search-result-content').textContent, content);
  assert.deepEqual(Array.from(doc.querySelectorAll('mark'), node => node.textContent), ['Brain', 'Brain']);
  assertOnlyTextMarkup(doc);
});

test('ordinary matches preserve casing, literal regex characters, count and links', async t => {
  const window = await search(t, 'TI+', [
    { title: 'TI+ and ti+', content: 'Use Ti+ here', url: '/wiki/ti/' },
    { title: 'TI+ remote', content: 'reference', url: 'https://reference.test/ti/' },
  ]);
  const doc = window.document;
  assert.equal(doc.querySelector('#search-stats').textContent, 'Found 2 results for "TI+"');
  assert.deepEqual(Array.from(doc.querySelectorAll('mark'), node => node.textContent), ['TI+', 'ti+', 'Ti+', 'TI+']);
  assert.deepEqual(Array.from(doc.querySelectorAll('.search-result-link'), node => node.href),
    ['https://example.test/TI-Toolbox/wiki/ti/', '']);
  assert.equal(doc.querySelectorAll('.search-result-link')[1].hasAttribute('href'), false);
  assert.equal(doc.querySelector('#no-results').style.display, 'none');
});

test('one match is a result, and its snippet is the text around the match', async t => {
  const content = 'first '.repeat(100) + 'the match is here ' + 'last '.repeat(100);
  const window = await search(t, 'match', [{ title: 'A page', content, url: '/TI-Toolbox/wiki/a/' }]);
  const doc = window.document;
  assert.equal(doc.querySelector('#search-stats').textContent, 'Found 1 result for "match"');
  const snippet = doc.querySelector('.search-result-content').textContent;
  assert.match(snippet, /^… first .*the match is here last .* …$/);
  assert.ok(snippet.length < 235, `${snippet.length} characters`);
  assert.equal(doc.querySelector('a').href, 'https://example.test/TI-Toolbox/wiki/a/');
});

// The order follows from the rules at the head of results.js, not from a run of it.
const GUIDE = [
  { title: 'Assistant', content: 'It can install and run on Windows or Linux.', url: '/wiki/assistant/' },
  { title: 'Fields', content: 'What is computed.', url: '/wiki/fields/', sections: [
    { id: 'two', title: 'Two channels', content: 'The envelope.' },
    { id: 'ti-max', title: 'TI_max and TI_normal', content: 'The largest envelope over directions.' },
  ] },
  { title: 'Windows', content: 'For Windows 11.', url: '/wiki/windows/', sections: [
    { id: 'get', title: 'Install the app', content: 'Run the installer.' },
  ] },
  { title: 'Ex search', content: 'Scores montages. TI_max is one of its fields.', url: '/wiki/ex-search/' },
];
const found = window => Array.from(window.document.querySelectorAll('.search-result-link'), a => new URL(a.href).pathname.replace('/TI-Toolbox/wiki', '') + new URL(a.href).hash);

test('every word is needed, in any order and place, and small words are not', async t => {
  assert.deepEqual(found(await search(t, 'install windows', GUIDE)), ['/windows/#get', '/assistant/']);
  assert.deepEqual(found(await search(t, 'how do I install on Windows?', GUIDE)), ['/windows/#get', '/assistant/']);
  assert.deepEqual(found(await search(t, 'windows envelope', GUIDE.slice(0, 1))), ['/assistant/']);
});

test('a heading beats the text, and the result opens that section', async t => {
  const window = await search(t, 'what is TI_max', GUIDE);
  assert.deepEqual(found(window), ['/fields/#ti-max', '/ex-search/']);
  const doc = window.document;
  assert.equal(doc.querySelector('.search-result-section').textContent, 'TI_max and TI_normal');
  assert.equal(doc.querySelector('.search-result-content').textContent, 'The largest envelope over directions.');
});

test('a hyphen is a space, a plural is its singular, and a title match opens the top', async t => {
  for (const query of ['ex-search', 'Ex Search']) {
    assert.deepEqual(found(await search(t, query, GUIDE)), ['/ex-search/'], query);
  }
  for (const query of ['channel', 'channels']) {
    assert.deepEqual(found(await search(t, query, GUIDE)), ['/fields/#two'], query);
  }
  assert.deepEqual(found(await search(t, 'windows', GUIDE)), ['/windows/', '/assistant/']);
});

test('a word in the middle of another counts only when nothing starts with it', async t => {
  const pages = [
    { title: 'A', content: 'SimulationConfig is a class.', url: '/wiki/a/' },
    { title: 'B', content: 'Configure it once.', url: '/wiki/b/' },
  ];
  assert.deepEqual(found(await search(t, 'config', pages)), ['/b/']);
  assert.deepEqual(found(await search(t, 'config', pages.slice(0, 1))), ['/a/']);
});

test('without a page that has every word, those with some of them are shown, and it says so', async t => {
  const window = await search(t, 'envelope zebra', GUIDE);
  assert.deepEqual(found(window), ['/fields/#two']);
  assert.match(window.document.querySelector('#search-stats').textContent, /No page has them all/);
});

test('no matches and whitespace query clear previous results', async t => {
  const window = await search(t, 'match', [{ title: 'match', content: 'body', url: '/wiki/a/' }]);
  for (const query of ['not found', '   ']) {
    window.performSearch(query);
    assert.equal(window.document.querySelector('#search-stats').textContent, '');
    assert.equal(window.document.querySelector('#search-results-list').children.length, 0);
    assert.equal(window.document.querySelector('#no-results').style.display, 'block');
  }
});

test('empty URL query preserves the initial empty search state', async t => {
  const window = await search(t, '', []);
  assert.equal(window.document.querySelector('#search-results-list').children.length, 0);
  assert.equal(window.document.querySelector('#search-stats').textContent, '');
  assert.equal(window.document.querySelector('#no-results').style.display, 'none');
});

test('result URLs cannot add attributes or execute script on a root-base preview', async t => {
  const window = await search(t, 'match', [
    { title: 'match unsafe scheme', content: '', url: 'javascript:alert(1)' },
    { title: 'match quote', content: '', url: '/wiki/" onclick="alert(1)' },
  ], '');
  const links = Array.from(window.document.querySelectorAll('.search-result-link'));
  assert.equal(links.length, 2);
  assert.equal(links[0].hasAttribute('href'), false);
  assert.equal(links[1].hasAttribute('onclick'), false);
  assert.equal(new URL(links[1].href).protocol, 'https:');
  assertOnlyTextMarkup(window.document);
});
