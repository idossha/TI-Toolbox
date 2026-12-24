---
layout: default
title: Search
permalink: /search/
search: false
---

<div class="search-page">
  <h1>Search</h1>
  <p class="search-input-container">
    <label class="sr-only" for="search-query">Search the documentation</label>
    <input type="search" id="search-query" placeholder="Search the documentation" class="search-input-large" autocomplete="off">
    <button id="search-submit-button" class="btn btn--primary" type="button">Search</button>
  </p>
  <noscript><p class="no-results">Search runs in the browser and needs JavaScript. The <a href="{{ '/wiki/' | relative_url }}">guide</a> lists every page.</p></noscript>

  <div id="search-results-container">
    <div id="search-stats" class="search-stats" aria-live="polite"></div>
    <div id="search-results-list"></div>
    <div id="no-results" class="no-results" hidden>
      <p>Nothing matches this search.</p>
      <p>Try fewer or different words.</p>
    </div>
  </div>
</div>

{%- comment -%} The developer pages rank after the guide: the list is the Developers sidebar in _data/nav.yml. {%- endcomment %}
<script type="application/json" id="search-developer-pages">{{ site.data.nav.developers.items | map: "url" | jsonify }}</script>
<script src="{{ '/assets/js/search/results.js' | relative_url }}"></script>
