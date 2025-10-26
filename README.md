# DocPixie

A lightweight multimodal RAG (Retrieval-Augmented Generation) library that uses vision AI instead of traditional embeddings or vector databases. DocPixie processes documents as images and uses vision language models for both document understanding and intelligent page selection.

![DocPixie Demo](screenshot.png)

## 🌟 Features

- **Vision-First Approach**: Documents processed as images using PyMuPDF, preserving visual information and formatting.
- **No Vector Database Required**: Eliminates the complexity of embeddings and vector storage.
- **Adaptive RAG Agent**: An intelligent agent that dynamically plans and executes tasks to answer your queries.
- **Multi-Provider Support**: Works with OpenAI GPT-4V, Anthropic Claude, and any model supported by OpenRouter.
- **Modern CLI Interface**: A beautiful and intuitive terminal UI built with Textual.
- **Conversation Aware**: Maintains context across multiple queries for a natural chat experience.
- **Pluggable Storage**: Supports local filesystem and in-memory storage backends.

## 🚀 Quick Start

### Installation

```bash
# Using uv (recommended)
uv pip install docpixie

# Using pip
pip install docpixie
```

Then, launch the CLI:
```bash
docpixie
```

### Basic Usage (as a library)

```python
import asyncio
from docpixie import DocPixie

async def main():
    # Initialize DocPixie, which will use environment variables for API keys.
    # For example, set OPENROUTER_API_KEY for the default OpenRouter provider.
    docpixie = DocPixie()

    # Add a document to the system.
    document = await docpixie.add_document("path/to/your/document.pdf")
    print(f"Added document: {document.name}")

    # Query the document with a question.
    result = await docpixie.query("What are the key findings?")
    print(f"Answer: {result.answer}")
    print(f"Pages used: {result.page_numbers}")

# Run the asynchronous main function.
asyncio.run(main())
```

### Using the CLI

Start the interactive terminal interface with a single command:

```bash
docpixie
```

The CLI provides a rich user experience with:
- Interactive document chat
- Document management (indexing, deletion)
- Conversation history
- Model configuration
- A command palette with shortcuts for all major actions

## 🛠️ Configuration

DocPixie can be configured via environment variables or directly in code.

### Environment Variables

```bash
# For OpenAI (default)
export OPENAI_API_KEY="your-openai-key"

# For Anthropic Claude
export ANTHROPIC_API_KEY="your-anthropic-key"

# For OpenRouter (recommended for access to a wide range of models)
export OPENROUTER_API_KEY="your-openrouter-key"
```

### In Code

You can also specify the provider and models directly when initializing `DocPixie`:

```python
from docpixie import DocPixie, DocPixieConfig

# Example configuration for Anthropic's Claude 3 Opus
config = DocPixieConfig(
    provider="anthropic",
    model="claude-3-opus-20240229",
    vision_model="claude-3-opus-20240229"
)

# Initialize DocPixie with the custom configuration
docpixie = DocPixie(config=config)
```

## 📚 Supported File Types

- **PDF files** (`.pdf`): Full multipage support.
- **Image files** (`.jpg`, `.jpeg`, `.png`, `.webp`): Each image is treated as a single-page document.
- More file types are coming soon!

## 🏗️ Architecture

DocPixie is built on a clean, modular architecture:

```
📁 Core Components
├── 🧠 Adaptive RAG Agent: Dynamically plans and executes tasks.
├── 👁️  Vision Processing: Converts documents to images using PyMuPDF.
├── 🔌 Provider System: A unified interface for different AI providers.
├── 💾 Storage Backends: Pluggable storage for local or in-memory data.
└── 🖥️  CLI Interface: A modern terminal UI powered by Textual.

📁 Processing Flow
1. Document → Images (via PyMuPDF for PDFs)
2. Vision-based summarization of the document.
3. Adaptive query processing by the RAG agent.
4. Intelligent page selection using vision models.
5. Synthesis of the final response from task results.
```

## 🎯 Use Cases

- **Research & Analysis**: Query academic papers, reports, and research documents.
- **Document Q&A**: Interactively question PDFs, contracts, and manuals.
- **Content Discovery**: Find specific information across large document collections.
- **Visual Document Processing**: Handle documents with charts, diagrams, and complex layouts that traditional text-based RAG systems struggle with.

## 🌍 Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `OPENAI_API_KEY` | Your OpenAI API key. | None |
| `ANTHROPIC_API_KEY` | Your Anthropic API key. | None |
| `OPENROUTER_API_KEY` | Your OpenRouter API key. | None |
| `DOCPIXIE_PROVIDER` | The AI provider to use. | `openai` |
| `DOCPIXIE_STORAGE_PATH` | The directory for local storage. | `./docpixie_data` |
| `DOCPIXIE_JPEG_QUALITY` | The image quality for JPEG conversion (1-100). | `90` |

## 📖 Documentation

For more detailed information, please refer to the docstrings within the source code.

## 🤝 Contributing

We welcome contributions! Please follow these steps:

1. Fork the repository.
2. Create a feature branch (`git checkout -b feature/your-amazing-feature`).
3. Commit your changes (`git commit -m 'Add your amazing feature'`).
4. Push to the branch (`git push origin feature/your-amazing-feature`).
5. Open a Pull Request.

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with [PyMuPDF](https://pymupdf.readthedocs.io/) for high-performance PDF processing.
- The beautiful CLI is powered by [Textual](https://textual.textualize.io/).
- Supports APIs from [OpenAI](https://openai.com/), [Anthropic](https://www.anthropic.com/), and [OpenRouter](https://openrouter.ai/).

---
