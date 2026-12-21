---
layout: installation
title: Quick start
permalink: /installation/
---

Three steps take you from the download to your first project: install the desktop app, start
Docker, which runs the scientific tools, and open a project folder.

<a id="install"></a>

## 1. Download TI-Toolbox {#download}

**You need** 32 GB of memory, of which Docker gets at least 20 GB, 4 processor cores and 20 GB of
free disk space, plus room for your projects. 64 GB and 8 cores are better. The optional
FreeSurfer and diffusion images need more disk: see [requirements]({{ site.baseurl }}/installation/dependencies/).

On a Mac, **Apple menu ▸ About This Mac** shows whether you have Apple Silicon or Intel.

{% include downloads.html %}

- **macOS:** open the DMG, drag TI-Toolbox to Applications, then open it.
- **Windows:** run the EXE installer, then open TI-Toolbox from the Start menu. The installer is
  unsigned, so SmartScreen warns: choose **More info ▸ Run anyway**.
- **Linux:** install the DEB with your package manager, or mark the AppImage executable and run it.
  Ubuntu needs `libfuse2` for the AppImage; see [Linux]({{ site.baseurl }}/installation/linux/).

## 2. Start Docker {#docker}
{: .next-screen}

Docker runs SimNIBS and the other scientific tools in a container. You install nothing else: no
SimNIBS, no X11 server.

- **macOS:** install [Docker Desktop](https://www.docker.com/products/docker-desktop/) for your
  Mac's chip, open it and wait until the engine is running. On Apple Silicon the scientific tools
  run under emulation. [More for macOS]({{ site.baseurl }}/installation/macos/)
- **Windows:** install [Docker Desktop](https://www.docker.com/products/docker-desktop/) with its
  WSL2 backend, open it and wait until the engine is running.
  [More for Windows]({{ site.baseurl }}/installation/windows/)
- **Linux:** install [Docker Engine](https://docs.docker.com/engine/install/) and Docker Compose
  for your distribution, start the engine and check that your account can run `docker version`.
  [More for Linux]({{ site.baseurl }}/installation/linux/)

## 3. Open a project {#project}

1. **Open TI-Toolbox** with Docker running.
2. **Choose your project folder** with Browse, or type its full path, then select **Open project**.
   A new, empty folder is fine: the first time, the app offers to add example data.
3. **Let the first launch finish.** The toolbox downloads its scientific environment, which needs
   internet access and takes a while.

Your project stays on your machine. **Switch project** in Overview opens another folder. Closing
the app stops its container and cancels running or queued jobs, after asking when there are any;
your files stay.

When a newer release exists, the app shows "TI-Toolbox X is available". Install the new download
as in step 1; the matching image downloads the next time you start the app.

[Explore your workspace]({{ site.baseurl }}/wiki/overview/){: .btn .btn--primary}
[Try the example data]({{ site.baseurl }}/wiki/example-data/){: .btn .btn--secondary}
{: .page-actions}

## Other ways to launch

<details markdown="1">
<summary>Use a terminal or a browser instead of the app</summary>

The [command-line launcher]({{ site.baseurl }}/installation/bash-cli/) starts the desktop app from a terminal, or your browser with `--browser`. That
page lists the two files to download, what the launcher needs, existing sessions and how to stop a container.
</details>

<a id="internal-colleague-testing"></a>

- **A remote or cluster machine:** see [HPC and remote machines]({{ site.baseurl }}/installation/hpc-apptainer/).
  A host with Docker uses the SSH browser route; Apptainer is not validated for v3.
- **From source:** follow the [developer setup]({{ site.baseurl }}/wiki/development/#source-setup).

## If something goes wrong {#troubleshooting}

[Troubleshooting]({{ site.baseurl }}/wiki/troubleshooting/) lists common problems by symptom, and where the logs are.
