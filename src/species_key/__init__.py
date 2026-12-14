"""Identification key of tardigrades: the key as data (model.py) and a deterministic engine that walks it (engine.py).

The public description is in docs/species_key.md.
"""
from species_key.engine import Answer, KeyEngine, Question
from species_key.model import DEFAULT_KEY, IMAGE_LICENCES, VIEWS, Image, Key, KeyFileError, load_key, parse_key

__all__ = ["Answer", "DEFAULT_KEY", "IMAGE_LICENCES", "Image", "Key", "KeyEngine", "KeyFileError", "Question",
           "VIEWS", "load_key", "parse_key"]
