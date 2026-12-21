# Slim AI-first Blender (idea 219): `source-build/build.sh --slim`.
#
# Starts with blender_ai.cmake (headless, everything for people off) and turns the big
# features of the tool itself off that an AI agent rarely needs. The result is smaller and
# builds faster; the helpers that need those features (Cycles caustics, MP4 video, fluid
# sims, Alembic) do not work in this build.
include(${CMAKE_CURRENT_LIST_DIR}/blender_ai.cmake)

# Renderer beyond EEVEE / Workbench: Cycles is the largest part of a Blender build.
set(WITH_CYCLES             OFF CACHE BOOL "" FORCE)
# Film and sound for rendered video, sound editing.
set(WITH_CODEC_FFMPEG       OFF CACHE BOOL "" FORCE)
set(WITH_CODEC_SNDFILE      OFF CACHE BOOL "" FORCE)
set(WITH_AUDASPACE          OFF CACHE BOOL "" FORCE)
# Physics and caches: Mantaflow fluid (pour, splash), Alembic, bullet rigid bodies.
set(WITH_MOD_FLUID          OFF CACHE BOOL "" FORCE)
set(WITH_ALEMBIC            OFF CACHE BOOL "" FORCE)
set(WITH_BULLET             OFF CACHE BOOL "" FORCE)
# Import / export of other formats (USD, glTF, OpenImageIO tools stay in the core).
set(WITH_OPENSUBDIV         OFF CACHE BOOL "" FORCE)
# Fonts for text objects stay (WITH_FREETYPE); OpenColorIO color management stays.
