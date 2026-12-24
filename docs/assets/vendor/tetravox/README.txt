# Tetravox engine, browser bundle

- Version: 0.10.0
- Commit: 1f7a88ea0b7c5f8add0954acc14c4ebf988676e5
- Source: https://github.com/idossha/tetravox
- Build: `pnpm install && pnpm wasm && pnpm bundle`, output in `packages/engine/dist/`
- Licence: GPL-3.0-only (`LICENSE`). Contains gl-matrix, MIT (`LICENSE-gl-matrix`).

`import { create } from './tetravox.js'`. Keep the folder whole: the module finds its worker and the
worker finds its WebAssembly by relative path. Needs WebGL2. Replace the folder to update it; there is
no compatibility promise between versions.

Changed here: the paths in the WebAssembly's error messages name `/Users/username`, not the builder's home folder.
