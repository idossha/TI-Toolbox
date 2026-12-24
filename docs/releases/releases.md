---
layout: releases
title: Releases
permalink: /releases/
---

What each release changed for the people who use it, newest first. The
[changelog]({{ site.baseurl }}/releases/changelog/) is the full technical record.

## 3.1.3, the latest release {#latest-v313--november-3-2026}

Released November 3, 2026. Simulations save less and finish sooner, the envelope maths is exact,
and analyses report how focal the stimulation is as well as the modulation. The
[3.1.3 release notes]({{ site.baseurl }}/releases/v3.1.3/) say what to re-run.

{% comment %} The release page's own Highlights, the same bullets the app's update popup shows. {% endcomment %}
{% capture notes %}{% include_relative v{{ site.data.downloads.version }}.md %}{% endcapture %}
{% assign parts = notes | split: "#### Highlights" %}
{% if parts.size > 1 %}{{ parts[1] | split: "#### " | first | markdownify }}{% endif %}

{% include downloads.html %}

The matching Docker image is `idossha/ti-toolbox:v3.1.3`; the desktop app downloads it the first
time it starts, or fetch it yourself with `docker pull idossha/ti-toolbox:v3.1.3`. The [quick start]({{ site.baseurl }}/installation/#install) walks through the
installation, and the source is on [GitHub](https://github.com/idossha/TI-Toolbox).
{: #download-links}

## Earlier releases {#earlier-releases}
{: .next-screen}

| Version | Released | What to check |
|---|---|---|
| [3.1.2]({{ site.baseurl }}/releases/v3.1.2/) | October 22, 2026 |  |
| [3.1.1]({{ site.baseurl }}/releases/v3.1.1/) | October 20, 2026 | Which EEG caps to re-apply |
| [3.1.0]({{ site.baseurl }}/releases/v3.1.0/) | October 9, 2026 | Which fsaverage outputs to re-run |
| [3.0.2]({{ site.baseurl }}/releases/v3.0.2/) | September 28, 2026 | Who must re-run DTI simulations |
| [3.0.1]({{ site.baseurl }}/releases/v3.0.1/) | September 23, 2026 |  |
| [3.0.0]({{ site.baseurl }}/releases/v3.0.0/#upgrading-from-2x) | September 20, 2026 | Upgrading from 2.x |
| [2.5.0]({{ site.baseurl }}/releases/v2.5.0/) | August 31, 2026 |  |
| [2.4.0]({{ site.baseurl }}/releases/v2.4.0/) | July 20, 2026 |  |
| [2.3.2]({{ site.baseurl }}/releases/v2.3.2/) | June 11, 2026 |  |
| [2.3.1]({{ site.baseurl }}/releases/v2.3.1/) | May 8, 2026 |  |
| [2.3.0]({{ site.baseurl }}/releases/v2.3.0/) | March 17, 2026 |  |
| [2.2.4]({{ site.baseurl }}/releases/v2.2.4/) | January 16, 2026 |  |
| [2.2.3]({{ site.baseurl }}/releases/v2.2.3/) | January 7, 2026 |  |
| [2.2.2]({{ site.baseurl }}/releases/v2.2.2/) | December 25, 2025 |  |
| [2.2.1]({{ site.baseurl }}/releases/v2.2.1/) | December 4, 2025 |  |
| [2.2.0]({{ site.baseurl }}/releases/v2.2.0/) | November 7, 2025 |  |
| [2.1.3]({{ site.baseurl }}/releases/v2.1.3/) | October 8, 2025 |  |
| [2.1.2]({{ site.baseurl }}/releases/v2.1.2/) | September 8, 2025 |  |
| [2.1.1]({{ site.baseurl }}/releases/v2.1.1/) | August 28, 2025 |  |
| [2.1.0]({{ site.baseurl }}/releases/v2.1.0/) | August 25, 2025 |  |
| [2.0.5]({{ site.baseurl }}/releases/v2.0.5/) | July 10, 2025 |  |
| [2.0.4]({{ site.baseurl }}/releases/v2.0.4/) | June 26, 2025 |  |
| [2.0.3]({{ site.baseurl }}/releases/v2.0.3/) | June 20, 2025 |  |
| [2.0.2]({{ site.baseurl }}/releases/v2.0.2/) | June 19, 2025 |  |
| [2.0.1]({{ site.baseurl }}/releases/v2.0.1/) | June 11, 2025 |  |
| [2.0.0]({{ site.baseurl }}/releases/v2.0.0/) | May 28, 2025 |  |

## Getting help

See [Troubleshooting]({{ site.baseurl }}/wiki/troubleshooting/),
[GitHub issues](https://github.com/idossha/TI-Toolbox/issues), or
[Discussions](https://github.com/idossha/TI-Toolbox/discussions).
