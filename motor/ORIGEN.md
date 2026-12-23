# Transcripción local en Windows x64

Visor 3 busca esta carpeta en `resources/transcribe-runtime`, junto a `app.asar`. Los programas y el modelo se ejecutan desde esa carpeta. El reconocimiento usa la CPU.

| Componente | Versión | Licencia |
| --- | --- | --- |
| whisper.cpp, `whisper/` | 1.9.0 para Windows x64 | [MIT](https://github.com/ggml-org/whisper.cpp/blob/v1.9.0/LICENSE) |
| Modelo multilingüe `models/ggml-base-q5_1.bin` | Revisión `362722b3fdcd2300b58a8286933ead1c48619667` | [MIT](https://github.com/openai/whisper/blob/main/LICENSE) |
| FFmpeg, `ffmpeg/` | `n9.0.2-982-g836df4e858-20261126`, Windows x64 con DLL independientes | [GNU LGPL 3.0](https://ffmpeg.org/legal.html) |

## Descargas verificadas

| Descarga | SHA-256 |
| --- | --- |
| [whisper-bin-x64.zip](https://github.com/ggml-org/whisper.cpp/releases/download/v1.9.0/whisper-bin-x64.zip) | `00c4304b6be363a224a4b69829df49009f74131df8c3ce6a5878b89a11cd26ef` |
| [ggml-base-q5_1.bin](https://huggingface.co/ggerganov/whisper.cpp/resolve/362722b3fdcd2300b58a8286933ead1c48619667/ggml-base-q5_1.bin) | `422f1ae452ade6f30a004d7e5c6a43195e4433bc370bf23fac9cc591f01a8898` |
| [Compilación FFmpeg LGPL para Windows](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-11-26-12-56/ffmpeg-n9.0.2-982-g836df4e858-win64-lgpl-shared-9.0.zip) | `f7ba27e7986a2d0835881e742a682dec17896f6dc2cdcf9e596f043d2763d894` |

El ejecutable y las DLL de FFmpeg provienen de la compilación compartida enlazada por el proyecto para Windows. El código fuente de FFmpeg está en la revisión `836df4e858`. [Descargas de FFmpeg](https://ffmpeg.org/download.html), [fuente exacta de FFmpeg](https://github.com/FFmpeg/FFmpeg/tree/836df4e858), [compilación FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-11-26-12-56).
