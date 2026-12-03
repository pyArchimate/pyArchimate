Extending pyArchimate
=====================

.. note::

   🔧 **Intermediate / Architecture** — Learn how to extend pyArchimate with custom readers, writers, properties, and profiles.

Introduction
~~~~~~~~~~~~

PyArchimate is designed as an extensible platform. Rather than modifying the core library, you can hook into extension points to:

- Add support for new file formats (custom readers)
- Export to new formats (custom writers)
- Extend models with domain-specific properties
- Integrate with your own workflows

This guide explains the patterns and APIs for each extension point.

Custom Readers
~~~~~~~~~~~~~~

**What is a reader?**

A reader is a function that fills an existing :py:class:`Model` from the parsed XML root of a
file. ``Model.read()`` loads the file (extracting ``model.xml`` first when the file is an Archi
``.archimate`` ZIP archive), then picks the reader from ``MODEL_READER_REGISTRY``: a list of
``ReaderEntry`` objects, tried in order, where the first entry whose ``tag_key`` appears in the
lower-cased root tag wins. PyArchimate registers built-in readers for:

- Open Group exchange format (root tag containing ``opengroup``)
- Archi native format (root tag containing ``archimate``)
- ARIS AML (root tag containing ``aml``, deprecated)

**How to create and register a custom reader**

Write a function ``reader(model, root)`` that adds concepts to ``model`` from the lxml ``root``
element, and register it with a ``ReaderEntry``. ``loader`` is a zero-argument callable
returning the reader, so heavy imports can be deferred:

.. code-block:: python

   from pyArchimate import Model, ArchiType
   from pyArchimate.constants import MODEL_READER_REGISTRY, ReaderEntry

   def mytool_reader(model, root):
       """Read <mytool><item name="..."/></mytool> files."""
       for item in root.iter("item"):
           model.add(ArchiType.ApplicationComponent, item.get("name"))

   # Insert first so it is tried before the built-in readers.
   MODEL_READER_REGISTRY.insert(0, ReaderEntry(tag_key="mytool", loader=lambda: mytool_reader))

**Using your custom reader**

No reader key is needed: the root tag selects it.

.. code-block:: python

   model = Model("Imported")
   model.read("export.xml")   # root tag <mytool> -> mytool_reader

Readers only handle XML input. For non-XML formats (CSV, JSON), parse the file yourself and
build the model with ``model.add()`` and ``model.add_relationship()``.

Custom Writers
~~~~~~~~~~~~~~

**What is a writer?**

A writer is a callable ``writer(model, file_path)`` that exports a :py:class:`Model` to a
file format. PyArchimate includes built-in writers for:

- Archi native format (``.archimate``, ``Writers.archi``)
- Open Group exchange format (``.xml``, ``Writers.archimate``)
- CSV (``Writers.csv``)

**How to create a custom writer**

.. code-block:: python

   import json

   def json_writer(model, file_path):
       """Write a Model to JSON format."""
       data = {
           "name": model.name,
           "elements": [{"name": e.name, "type": e.type} for e in model.elements],
       }
       with open(file_path, "w") as f:
           json.dump(data, f, indent=2)
       return json.dumps(data)

**How to use a custom writer**

Pass the callable to ``Model.write``, or register it under a key once and refer to it by name:

.. code-block:: python

   model.write("output.json", writer=json_writer)

   from pyArchimate.writers import register_writer

   register_writer("json", json_writer)
   model.write("output.json", writer="json")

Without ``writer``, ``Model.write`` picks the format from the extension: ``.archimate`` gives
the Archi writer, anything else the Open Group exchange writer.

Custom Properties and Profiles
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

**What are properties?**

Elements and relationships support arbitrary **properties** — key-value pairs for metadata beyond standard attributes. Properties allow you to attach domain-specific information without modifying the core model.

**How to set properties**

.. code-block:: python

   from pyArchimate import Model, ArchiType

   model = Model(name="My Model")
   element = model.add_element(
       name="Critical System",
       element_type=ArchiType.ApplicationService
   )

   # Set custom properties
   element.set_property("owner", "John Doe")
   element.set_property("cost", "500000")
   element.set_property("risk_level", "high")

**How to get properties**

.. code-block:: python

   owner = element.get_property("owner")
   cost = element.get_property("cost")

**How to preserve properties during round-trip**

When you read and write a model, properties are preserved in the native ArchiMate XML format. For custom formats, ensure your reader and writer handle the properties dictionary:

.. code-block:: python

   # In your custom reader
   element.set_property("custom_field", value)

   # In your custom writer
   for key, value in element.get_properties().items():
       # Serialize property to your format

Logging Integration
~~~~~~~~~~~~~~~~~~~

PyArchimate uses Python's standard ``logging`` module. To debug your extensions, configure logging:

.. code-block:: python

   import logging

   # Set pyArchimate's logger to DEBUG level
   logging.getLogger('pyArchimate').setLevel(logging.DEBUG)

   # Add a console handler to see log output
   handler = logging.StreamHandler()
   handler.setLevel(logging.DEBUG)
   formatter = logging.Formatter('%(name)s - %(levelname)s - %(message)s')
   handler.setFormatter(formatter)
   logging.getLogger('pyArchimate').addHandler(handler)

**Common logging points:**

- Model.read() logs the reader and file being loaded
- Model.write() logs the writer and file being written
- Element and relationship operations log validation results
- Readers/writers log parsing and serialization steps

Plugin Architecture Notes
~~~~~~~~~~~~~~~~~~~~~~~~~

**Current plugin model**

PyArchimate uses a registry-based plugin model:

- Readers are registered in ``MODEL_READER_REGISTRY`` (a dictionary)
- Writers are added as writer class instances
- Validation rules are defined in ``checker_rules.yml``

**Extending the validation layer**

To add custom validation rules, you can:

1. Modify ``checker_rules.yml`` (for changes to allowed element/relationship types in specific contexts)
2. Programmatically call validation functions and add your own checks

Example:

.. code-block:: python

   from pyArchimate import Model
   from pyArchimate.validation import check_valid_relationship

   model = Model.read("mymodel.archimate")

   # Add custom validation
   for relationship in model.relationships:
       if relationship.documentation is None:
           print(f"Warning: Relationship {relationship.id} has no documentation")

**Future plugin roadmap**

The pyArchimate team plans to support:

- Event hooks for model changes (e.g., on_element_added, on_write)
- Custom viewpoint definitions
- Plugin discovery and dynamic loading

Check the project repository for the latest information on upcoming plugin features.

See Also
~~~~~~~~

- :doc:`../architecture` — How pyArchimate is organized
- :doc:`element-hierarchy` — Working with hierarchies
- :doc:`visual-styling` — Customizing diagram appearance
- :doc:`../getting-started` — Quick start guide
