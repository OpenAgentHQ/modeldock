# Glossary

This glossary explains key terms used throughout ModelDock's
documentation and source code.

## Runtime

A runtime is software responsible for loading and executing
machine learning models. ModelDock interacts with runtimes
to manage local models.

**Example:** Ollama is a runtime that can run language models
on a local machine.

## Adapter

An adapter connects ModelDock's core functionality to a
specific external system by implementing a defined interface.

**Example:** `OllamaRuntime` implements the operations needed
to communicate with Ollama.

## Port

A port is an interface that defines the operations an adapter
must provide. Ports allow ModelDock's core logic to work
independently of specific implementations.

**Example:** `RuntimePort` defines the contract that runtime
adapters implement.

## Catalog

A catalog is a collection of available models and their
metadata, such as names, categories, capabilities, and
available variants.

ModelDock uses catalog information to help users discover
and select models.

## Variant

A variant is a specific version or configuration of a model.
Variants may differ in parameter count, quantization level,
or memory requirements.

**Example:** `llama3:8b` and `llama3:70b` are different
variants of the Llama 3 model.