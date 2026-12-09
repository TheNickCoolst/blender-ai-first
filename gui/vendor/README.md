# three-live.min.js

three.js r170 (MIT, `LICENSE-three.txt`) with `OrbitControls`, `GLTFLoader` and
`RoomEnvironment`, bundled into one file so that `gui/live.html` needs no network. Built from
`three-live.entry.js`:

```
npm i three@0.170.0 esbuild@0.24.0
npx esbuild three-live.entry.js --bundle --format=esm --minify --legal-comments=inline \
    --outfile=three-live.min.js
```
