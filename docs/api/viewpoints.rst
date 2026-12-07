Viewpoints API
==============

.. note::

   ⚙️ **Advanced / API Reference** — Complete reference for working with ArchiMate viewpoints and viewpoint-related APIs.

Overview
~~~~~~~~

Viewpoints are standard perspectives on an ArchiMate model, each targeting a specific stakeholder group. PyArchimate provides tools to:

- List the standard viewpoints and look one up by its slug
- Assign elements to viewpoints (and remove them)
- Find the elements and views assigned to a viewpoint
- Set a view's primary viewpoint

pyArchimate records which elements and views belong to a viewpoint; it does not check
which element types a viewpoint allows.

The two main modules for viewpoint operations are:

- :py:mod:`pyArchimate.viewpoint` — Core viewpoint definitions and utilities
- :py:mod:`pyArchimate.viewpoint_registry` — Registry of all standard ArchiMate viewpoints

Standard Viewpoints
~~~~~~~~~~~~~~~~~~~

pyArchimate's registry (``pyArchimate.viewpoint_registry.STANDARD_VIEWPOINTS``) holds 13
standard viewpoints. Use the slug wherever an API takes a viewpoint:

.. list-table::
   :header-rows: 1
   :widths: 18 35 47

   * - Slug
     - Name
     - Purpose
   * - ``stakeholder``
     - Stakeholder Viewpoint
     - Addresses stakeholder concerns and requirements
   * - ``capability``
     - Capability Viewpoint
     - Shows capability maps and realisation
   * - ``organization``
     - Organization Viewpoint
     - Shows the organizational structure
   * - ``actor``
     - Actor Cooperation Viewpoint
     - Shows cooperation between business actors
   * - ``technology``
     - Technology Viewpoint
     - Shows the technology infrastructure and platforms
   * - ``physical``
     - Physical Viewpoint
     - Shows physical infrastructure and networks
   * - ``service``
     - Application Service Viewpoint
     - Shows the application services and realisation
   * - ``implementation``
     - Implementation and Deployment Viewpoint
     - Shows mapping of components to infrastructure
   * - ``migration``
     - Migration Viewpoint
     - Shows transition between current and target states
   * - ``strategy``
     - Strategy Viewpoint
     - Shows strategic goals, drivers, and principles
   * - ``business``
     - Business Process Viewpoint
     - Shows business processes and their relationships
   * - ``application``
     - Application Cooperation Viewpoint
     - Shows application component interactions
   * - ``infrastructure``
     - Infrastructure Viewpoint
     - Shows the hardware and communication infrastructure

API Reference
~~~~~~~~~~~~~

.. automodule:: pyArchimate.viewpoint
   :members:
   :undoc-members:
   :show-inheritance:

.. automodule:: pyArchimate.viewpoint_registry
   :members:
   :undoc-members:
   :show-inheritance:

Usage Examples
~~~~~~~~~~~~~~

**List the standard viewpoints**

.. code-block:: python

   from pyArchimate import Model

   model = Model("my model")
   for viewpoint in model.get_viewpoints():
       print(f"{viewpoint.name} ({viewpoint.id}): {viewpoint.description}")

**Look up a viewpoint by its slug**

.. code-block:: python

   from pyArchimate.viewpoint_registry import get_viewpoint, validate_viewpoint_slug

   business = get_viewpoint("business")  # None for an unknown slug
   print(business.name)  # Business Process Viewpoint

   validate_viewpoint_slug("business-process")  # raises ValueError, listing the valid slugs

**Assign an element to a viewpoint**

.. code-block:: python

   element.assign_viewpoint("business")  # ValueError for an unknown slug
   print(element.viewpoints)  # ['business']
   element.remove_viewpoint("business")

**Find the elements and views of a viewpoint**

.. code-block:: python

   elements = model.get_elements_by_viewpoint("technology")
   views = model.get_views_by_viewpoint("technology")

**Set a view's primary viewpoint**

.. code-block:: python

   view.set_primary_viewpoint("application")
   print(view.primary_viewpoint)  # application

New to This Topic?
~~~~~~~~~~~~~~~~~~

If you're new to viewpoints, start with:

- :doc:`../concepts` — Introduction to viewpoints and their role in ArchiMate
- :doc:`../guides/element-hierarchy` — Understanding element organization
- :doc:`../getting-started` — Getting started with pyArchimate

See Also
~~~~~~~~

- :doc:`element` — Element API reference
- :doc:`model` — Model API reference
- :doc:`../architecture` — Package structure and architecture
