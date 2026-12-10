# Wave 44 Extensions Pack

Ready-to-use extensions implementing ideas **#227 (`mem`)**, **#231 (`spatial`)**, and
**#237 (`note`)** without modifying `kit.py` or `clientlib.py`.

## Usage

Enable the pack for a session:

```sh
BLENDER_AI_FIRST_EXTENSIONS=extensions_pack python3 client.py help
BLENDER_AI_FIRST_EXTENSIONS=extensions_pack python3 client.py start
BLENDER_AI_FIRST_EXTENSIONS=extensions_pack python3 client.py note style "minimalist studio"
BLENDER_AI_FIRST_EXTENSIONS=extensions_pack python3 client.py spatial
BLENDER_AI_FIRST_EXTENSIONS=extensions_pack python3 client.py mem --top 5
```

Or copy individual `NAME.py` and `NAME.blender.py` pairs into `extensions/`.
