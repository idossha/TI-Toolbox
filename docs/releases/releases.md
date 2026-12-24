---
layout: releases
title: Releases
permalink: /releases/
---

What each release changed for the people who use it, newest first. The
[changelog]({{ site.baseurl }}/releases/changelog/) is the full technical record.

## 3.2.0, the latest release {#latest}

Released December 24, 2026. [Release notes]({{ site.baseurl }}/releases/v3.2.0/)

{% comment %} The release page's own Highlights, the same bullets the app's update popup shows. {% endcomment %}
{% capture notes %}{% include_relative v{{ site.data.downloads.version }}.md %}{% endcapture %}
{% assign parts = notes | split: "#### Highlights" %}
{% if parts.size > 1 %}{{ parts[1] | split: "#### " | first | markdownify }}{% endif %}

[Install or update to {{ site.data.downloads.version }}]({{ site.baseurl }}/installation/#download){: .btn .btn--primary}
{: #download-links}

The desktop app downloads its Docker image, `idossha/ti-toolbox:v3.2.0`, the first time it starts.
The source is on [GitHub](https://github.com/idossha/TI-Toolbox).

## Release timeline {#earlier-releases}
{: .next-screen}

{% include timeline.html %}

## Getting help

See [Troubleshooting]({{ site.baseurl }}/wiki/troubleshooting/),
[GitHub issues](https://github.com/idossha/TI-Toolbox/issues), or
[Discussions](https://github.com/idossha/TI-Toolbox/discussions).
