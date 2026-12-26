# Licences tierces

## YT2MD
`moteur/lot.py` et `moteur/base_lot.py` sont adaptés de [YT2MD](https://github.com/lfpoulain/yt2md), et `moteur/yt2md/` contient une partie de son code (version e371f6f), modifiée : lecture du son par groupes, langue mal reconnue, choix du modèle, température 0. Licence MIT :

```
MIT License

Copyright (c) 2026 lfpoulain

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Polices Space Grotesk et Atkinson Hyperlegible
`app/polices/` contient [Space Grotesk](https://github.com/floriankarsten/space-grotesk) et [Atkinson Hyperlegible](https://github.com/google/fonts/tree/main/ofl/atkinsonhyperlegible) (Braille Institute), non modifiées. Licence SIL Open Font License 1.1, textes complets à côté des polices.

## Téléchargés par la personne avec le moteur vidéo (non livrés)
Adresses et empreintes exactes : `app/moteur_liste.json`, `app/moteur_liste_amd.json` et `app/catalogue.json`. Chaque programme garde sa licence dans son dossier.
- [Python](https://www.python.org) 3.12 (PSF), [Node.js](https://nodejs.org) 24 (MIT), [llama.cpp](https://github.com/ggml-org/llama.cpp) b11960 pour les cartes NVIDIA avec les bibliothèques CUDA de NVIDIA (licence NVIDIA), b13590 et b10950 en version Vulkan pour les cartes AMD, b11576 pour le processeur (MIT).
- [FFmpeg](https://ffmpeg.org) 9.0.2, version de [gyan.dev](https://www.gyan.dev/ffmpeg/builds/) (GPL 3).
- [PyTorch](https://pytorch.org) (BSD), [Transformers](https://github.com/huggingface/transformers) (Apache-2.0), [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense), [yt-dlp-ejs](https://github.com/yt-dlp/ejs) (Unlicense, MIT, ISC) et leurs dépendances.
- Modèles [Qwen](https://huggingface.co/Qwen) : Qwen3.5, Qwen3-ASR, Qwen3-ForcedAligner (Apache-2.0). Pour les cartes AMD, Qwen3-ASR vient au format GGUF de [ggml-org](https://huggingface.co/ggml-org/Qwen3-ASR-1.7B-GGUF) (Apache-2.0).

## Qwen3-Embedding-0.6B (non livré)
Modèle de recherche par le sens, téléchargé avec le moteur sur une grande carte, sinon si la personne clique dans Réglages, depuis https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF. Licence Apache-2.0.

## bge-reranker-v2-m3 (non livré)
Modèle qui classe les réponses les plus utiles en premier, téléchargé avec le modèle de sens. Modèle de [BAAI](https://huggingface.co/BAAI/bge-reranker-v2-m3), licence Apache-2.0 ; adresse et empreinte exactes du fichier : `app/catalogue.json`.

## Obscura 0.2.9 (non livré)
Navigateur sans fenêtre facultatif, téléchargé si la personne clique dans Réglages, depuis https://github.com/h4ckf0r0day/obscura. Licence Apache-2.0 ; il est livré avec deux fichiers d’exécution de Microsoft Visual C++.

## Relecteur des preuves (non livré)
Petit modèle facultatif, téléchargé si la personne clique dans Réglages. Licence du modèle : CC BY-SA 4.0. Il part de [mdeberta-v3-base](https://huggingface.co/microsoft/mdeberta-v3-base) (Microsoft, MIT) et a appris sur MultiNLI, PAWS-X, la documentation de Kubernetes (CC BY 4.0) et MDN Web Docs (CC BY-SA 2.5 ou plus récente) ; crédits complets et liste des pages : `CREDITS.md` et `pages.txt`, publiés [avec le modèle](../../releases/tag/relecteur-1). Son fichier `programme.zip` contient ce qu'il faut pour le faire marcher, non modifié, avec les textes des licences dans `licences/` :
- [Python](https://www.python.org) 3.13 (PSF), [ONNX Runtime](https://github.com/microsoft/onnxruntime) 1.32.0 (MIT), [NumPy](https://numpy.org) 2.5.5 (BSD-3-Clause et autres), [tokenizers](https://github.com/huggingface/tokenizers) 0.23.3 (Apache-2.0).

## pypdfium2 5.15.2 et PDFium
`cycle/bibliotheques/` contient [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) (BSD-3-Clause ou Apache-2.0) et PDFium, le moteur PDF de Chrome, non modifiés (Windows 64 bits). Textes des licences, dépendances comprises : `cycle/bibliotheques/pypdfium2_licences/`.
