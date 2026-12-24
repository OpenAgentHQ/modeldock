# ModelDock SDK Cookbook
This cookbook provides practical examples of using the
ModelDock Python SDK to discover, install, and load models,
inspect the local cache, and generate responses using Ollama.


## Prerequisites

Install ModelDock using pip:

```bash
pip install modeldock
```

Import the library in your Python script:

```python
import modeldock as md
```

## Search for models

Use `md.search()` to find models matching a search query.

```python
import modeldock as md

models = md.search("llama")

print(len(models))
print([model.name for model in models[:5]])
```

Example output:

```text
41
['llama3.1', 'llama3.2', 'llama3', 'codellama', 'llama2']
```

The search returns a list of model objects. The example
uses list slicing to display the first five model names.

The number and order of results may vary as the catalog
changes.

## Inspect the local cache

### Get the cache directory

Use `md.cache.path()` to retrieve the local cache directory.

```python
import modeldock as md

print(md.cache.path())
```

Example output on Windows:

```text
C:\Users\username\AppData\Local\modeldock\modeldock\Cache\models
```

The actual path depends on your operating system and
configuration.

### Check cache status

Use `md.cache.status()` to inspect cache entries.

```python
import modeldock as md

print(md.cache.status())
```

Example output when no cache entries are reported:

```text
[]
```

An empty list indicates that no cache entries were
returned.

> **Note:** If Ollama is unavailable, you may see a
> `Runtime ollama not available` warning while running
> these examples.
## Install a model

The following examples require Ollama to be installed
and running, along with the optional Ollama Python dependency.

```bash
pip install "modeldock[ollama]"
```

Use `md.install()` to request installation of a model
by specifying its name and tag.

```python
import modeldock as md

model = md.install("qwen2.5:0.5b")
print(model)
```

Example output with the model already available locally:

```text
name='qwen2.5' tag='0.5b' backend=<RuntimeBackend.OLLAMA: 'ollama'>
```

The returned `ModelRef` identifies the model, its tag,
and its runtime backend.

A first-time download requires an internet connection
and sufficient disk space.

## List installed models

Use `md.installed()` to retrieve models available
in the local runtime.

```python
import modeldock as md

models = md.installed()
print(models)
```

Example output:

```text
[ModelRef(name='qwen2.5', tag='0.5b', backend=<RuntimeBackend.OLLAMA: 'ollama'>)]
```

The output depends on which models are installed locally.

## Load a model

Use `md.load()` to obtain a client for an installed model.

```python
import modeldock as md

client = md.load("qwen2.5:0.5b", auto_install=False)

print(type(client))
```

Example output:

```text
<class 'ollama._client.Client'>
```

Setting `auto_install=False` prevents automatic installation
when the requested model is missing.

## Generate a response

Use the returned Ollama client to generate text from a prompt.

```python
import modeldock as md

model_name = "qwen2.5:0.5b"

client = md.load(model_name, auto_install=False)

response = client.generate(
    model=model_name,
    prompt="What is Python? Answer in one sentence."
)

print(response.response)
```

Example output (excerpt):

```text
Python is a high-level, general-purpose programming language created by Guido van Rossum and first released in 1991.
```

Generated responses may vary between runs.

> **Note:** ModelDock does not sandbox model execution.
> Only run models from trusted sources. See
> [SECURITY.md](../SECURITY.md) for more information.