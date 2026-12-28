# Licences of the software that CV Scorer uses

CV Scorer's own code is under the [MIT licence](LICENSE). The [libraries in the panel](#libraries-in-the-panel) are part of this repository. Setup downloads everything else to your computer from the places linked here. Each part keeps its own licence.

This list was checked against each project's own licence information. If the two ever differ, theirs is correct.

## Programs, models and other files

| Name | Used for | Licence |
|---|---|---|
| [Python](https://www.python.org) | Running CV Scorer | [PSF-2.0](https://docs.python.org/3/license.html) |
| [LanguageTool 6.6](https://languagetool.org) | Grammar | LGPL-2.1-or-later. It includes other libraries, listed in its `third-party-licenses` folder |
| [Eclipse Temurin 21](https://adoptium.net) (Java) | Running LanguageTool | GPL-2.0 with the Classpath Exception |
| [all-MiniLM-L6-v2](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) | Comparing meaning | Apache-2.0 |
| [Ollama](https://github.com/ollama/ollama) | Running the language model | MIT |
| [Qwen3 4B](https://ollama.com/library/qwen3) | Suggested wording | Apache-2.0 |
| [Node.js](https://nodejs.org) | Making the certificate for Word | MIT. It includes other libraries, listed in its `LICENSE` file |
| [office-addin-dev-certs 3.0.1](https://www.npmjs.com/package/office-addin-dev-certs) | Making the certificate for Word | MIT. The packages that it needs use the MIT, ISC, BSD and Blue Oak licences |
| [ESCO](https://esco.ec.europa.eu) | Names of skills and roles in `server/profiles`, chosen and adapted for CV Scorer | [Free to use with attribution](https://esco.ec.europa.eu/en/use-esco/download/privacy-statement). This service uses the ESCO classification of the European Commission |
| [office.js](https://github.com/OfficeDev/office-js) | The Word add-in. Word loads it from Microsoft each time | [Microsoft's own terms](https://github.com/OfficeDev/office-js/blob/release/LICENSE.md) |

## Python libraries

Some of these include smaller parts under other licences. After setup, you can read the full texts in `.venv\Lib\site-packages`.

| Library | Version | Licence |
|---|---|---|
| [annotated-doc](https://pypi.org/project/annotated-doc/0.0.7/) | 0.0.7 | MIT |
| [annotated-types](https://pypi.org/project/annotated-types/0.8.0/) | 0.8.0 | MIT |
| [anyio](https://pypi.org/project/anyio/4.16.0/) | 4.16.0 | MIT |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 | MIT-0 |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/) | 3.5.3 | MIT |
| [click](https://pypi.org/project/click/8.5.1/) | 8.5.1 | BSD-3-Clause |
| [cloudpickle](https://pypi.org/project/cloudpickle/3.1.3/) | 3.1.3 | BSD-3-Clause |
| [colorama](https://pypi.org/project/colorama/0.4.6/) | 0.4.6 | BSD-3-Clause |
| [cryptography](https://pypi.org/project/cryptography/51.0.1/) | 51.0.1 | Apache-2.0 OR BSD-3-Clause |
| [fastapi](https://pypi.org/project/fastapi/0.169.0/) | 0.169.0 | MIT |
| [filelock](https://pypi.org/project/filelock/4.7.0/) | 4.7.0 | MIT |
| [fsspec](https://pypi.org/project/fsspec/2026.9.0/) | 2026.9.0 | BSD-3-Clause |
| [h11](https://pypi.org/project/h11/0.16.0/) | 0.16.0 | MIT |
| [hf-xet](https://pypi.org/project/hf-xet/1.8.2/) | 1.8.2 | Apache-2.0 |
| [httpcore2](https://pypi.org/project/httpcore2/2.18.2/) | 2.18.2 | BSD-3-Clause |
| [httpx2](https://pypi.org/project/httpx2/2.18.2/) | 2.18.2 | BSD-3-Clause |
| [huggingface_hub](https://pypi.org/project/huggingface_hub/2.8.0/) | 2.8.0 | Apache-2.0 |
| [idna](https://pypi.org/project/idna/3.22/) | 3.22 | BSD-3-Clause |
| [Jinja2](https://pypi.org/project/Jinja2/3.1.6/) | 3.1.6 | BSD-3-Clause |
| [joblib](https://pypi.org/project/joblib/1.6.0/) | 1.6.0 | BSD-3-Clause |
| [kernels](https://pypi.org/project/kernels/0.19.3/) | 0.19.3 | Apache-2.0 |
| [lxml](https://pypi.org/project/lxml/6.2.1/) | 6.2.1 | BSD-3-Clause |
| [markdown-it-py](https://pypi.org/project/markdown-it-py/4.4.0/) | 4.4.0 | MIT |
| [MarkupSafe](https://pypi.org/project/MarkupSafe/3.0.4/) | 3.0.4 | BSD-3-Clause |
| [mdurl](https://pypi.org/project/mdurl/0.1.2/) | 0.1.2 | MIT |
| [mpmath](https://pypi.org/project/mpmath/1.3.0/) | 1.3.0 | BSD-3-Clause |
| [narwhals](https://pypi.org/project/narwhals/2.31.0/) | 2.31.0 | MIT |
| [networkx](https://pypi.org/project/networkx/3.7/) | 3.7 | BSD-3-Clause |
| [numpy](https://pypi.org/project/numpy/2.5.5/) | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| [opentelemetry-api](https://pypi.org/project/opentelemetry-api/1.46.2/) | 1.46.2 | Apache-2.0 |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 | Apache-2.0 OR BSD-2-Clause |
| [pdfminer.six](https://pypi.org/project/pdfminer.six/20260107/) | 20260107 | MIT |
| [pdfplumber](https://pypi.org/project/pdfplumber/0.11.11/) | 0.11.11 | MIT |
| [pillow](https://pypi.org/project/pillow/13.0.0/) | 13.0.0 | MIT-CMU |
| [pycparser](https://pypi.org/project/pycparser/3.12/) | 3.12 | BSD-3-Clause |
| [pydantic](https://pypi.org/project/pydantic/2.14.4/) | 2.14.4 | MIT |
| [pydantic_core](https://pypi.org/project/pydantic_core/2.50.5/) | 2.50.5 | MIT |
| [Pygments](https://pypi.org/project/Pygments/2.21.1/) | 2.21.1 | BSD-2-Clause |
| [pypdfium2](https://pypi.org/project/pypdfium2/5.16.1/) | 5.16.1 | BSD-3-Clause and Apache-2.0 |
| [python-docx](https://pypi.org/project/python-docx/1.2.0/) | 1.2.0 | MIT |
| [PyYAML](https://pypi.org/project/PyYAML/6.0.5/) | 6.0.5 | MIT |
| [regex](https://pypi.org/project/regex/2026.12.28/) | 2026.12.28 | Apache-2.0 AND CNRI-Python |
| [rich](https://pypi.org/project/rich/15.0.0/) | 15.0.0 | MIT |
| [safetensors](https://pypi.org/project/safetensors/0.8.0/) | 0.8.0 | Apache-2.0 |
| [scikit-learn](https://pypi.org/project/scikit-learn/1.10.0/) | 1.10.0 | BSD-3-Clause |
| [scipy](https://pypi.org/project/scipy/1.18.1/) | 1.18.1 | BSD-3-Clause |
| [sentence-transformers](https://pypi.org/project/sentence-transformers/6.3.0/) | 6.3.0 | Apache-2.0 |
| [setuptools](https://pypi.org/project/setuptools/84.2.1/) | 84.2.1 | MIT |
| [shellingham](https://pypi.org/project/shellingham/1.5.4/) | 1.5.4 | ISC |
| [starlette](https://pypi.org/project/starlette/1.11.2/) | 1.11.2 | BSD-3-Clause |
| [sympy](https://pypi.org/project/sympy/1.14.0/) | 1.14.0 | BSD-3-Clause |
| [threadpoolctl](https://pypi.org/project/threadpoolctl/3.8.0/) | 3.8.0 | BSD-3-Clause |
| [tokenizers](https://pypi.org/project/tokenizers/0.23.3/) | 0.23.3 | Apache-2.0 |
| [tomlkit](https://pypi.org/project/tomlkit/0.15.3/) | 0.15.3 | MIT |
| [torch](https://pypi.org/project/torch/2.16.0/) | 2.16.0 | Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib |
| [tqdm](https://pypi.org/project/tqdm/4.70.2/) | 4.70.2 | MPL-2.0 AND MIT |
| [transformers](https://pypi.org/project/transformers/5.27.1/) | 5.27.1 | Apache-2.0 |
| [truststore](https://pypi.org/project/truststore/0.10.5/) | 0.10.5 | MIT |
| [typer](https://pypi.org/project/typer/0.30.1/) | 0.30.1 | MIT |
| [typing-inspection](https://pypi.org/project/typing-inspection/0.4.5/) | 0.4.5 | MIT |
| [typing_extensions](https://pypi.org/project/typing_extensions/4.16.0/) | 4.16.0 | PSF-2.0 |
| [uvicorn](https://pypi.org/project/uvicorn/0.58.0/) | 0.58.0 | BSD-3-Clause |

## Only used for testing

| Library | Licence |
|---|---|
| [pytest](https://pypi.org/project/pytest/) | MIT |
| [httpx2](https://pypi.org/project/httpx2/) | BSD-3-Clause |

## Libraries in the panel

The panel for the web page, Chrome and Word includes these. The full texts are in [panel/licences.md](panel/licences.md).

| Library | Version | Licence |
|---|---|---|
| [@radix-ui/react-collection](https://www.npmjs.com/package/@radix-ui/react-collection) | 1.2.6 | MIT |
| [@radix-ui/react-compose-refs](https://www.npmjs.com/package/@radix-ui/react-compose-refs) | 1.1.7 | MIT |
| [@radix-ui/react-context](https://www.npmjs.com/package/@radix-ui/react-context) | 1.3.2 | MIT |
| [@radix-ui/react-direction](https://www.npmjs.com/package/@radix-ui/react-direction) | 1.2.2 | MIT |
| [@radix-ui/react-id](https://www.npmjs.com/package/@radix-ui/react-id) | 1.1.9 | MIT |
| [@radix-ui/react-presence](https://www.npmjs.com/package/@radix-ui/react-presence) | 1.1.17 | MIT |
| [@radix-ui/react-primitive](https://www.npmjs.com/package/@radix-ui/react-primitive) | 2.2.6 | MIT |
| [@radix-ui/react-roving-focus](https://www.npmjs.com/package/@radix-ui/react-roving-focus) | 1.3.1 | MIT |
| [@radix-ui/react-slot](https://www.npmjs.com/package/@radix-ui/react-slot) | 1.5.6 | MIT |
| [@radix-ui/react-tabs](https://www.npmjs.com/package/@radix-ui/react-tabs) | 1.2.8 | MIT |
| [@radix-ui/react-use-callback-ref](https://www.npmjs.com/package/@radix-ui/react-use-callback-ref) | 1.1.9 | MIT |
| [@radix-ui/react-use-controllable-state](https://www.npmjs.com/package/@radix-ui/react-use-controllable-state) | 1.3.6 | MIT |
| [@radix-ui/react-use-effect-event](https://www.npmjs.com/package/@radix-ui/react-use-effect-event) | 0.0.9 | MIT |
| [@radix-ui/react-use-is-hydrated](https://www.npmjs.com/package/@radix-ui/react-use-is-hydrated) | 0.1.5 | MIT |
| [@radix-ui/react-use-layout-effect](https://www.npmjs.com/package/@radix-ui/react-use-layout-effect) | 1.1.8 | MIT |
| [@radix-ui/utils](https://www.npmjs.com/package/@radix-ui/utils) | 0.0.8 | MIT |
| [class-variance-authority](https://www.npmjs.com/package/class-variance-authority) | 0.7.1 | Apache-2.0 |
| [clsx](https://www.npmjs.com/package/clsx) | 2.1.1 | MIT |
| [react-dom](https://www.npmjs.com/package/react-dom) | 19.3.1 | MIT |
| [react](https://www.npmjs.com/package/react) | 19.3.1 | MIT |
| [scheduler](https://www.npmjs.com/package/scheduler) | 0.28.0 | MIT |
| [tailwind-merge](https://www.npmjs.com/package/tailwind-merge) | 3.7.3 | MIT |
| [tailwindcss](https://www.npmjs.com/package/tailwindcss) | 4.3.5 | MIT |

The button, tabs and text box come from [shadcn/ui](https://ui.shadcn.com) (MIT), with small changes. Building the panel also uses [Vite](https://vite.dev) (MIT) and [TypeScript](https://www.typescriptlang.org) (Apache-2.0), which are not part of the result.
