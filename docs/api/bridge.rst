Bridge API (jArchi)
===================

.. note::

   ⚙️ **Advanced / API Reference** — The JSON bridge used by the Archi scripts. Archi users
   start with :doc:`../guides/jarchi-getting-started`; this page is for people who write
   their own client.

Overview
~~~~~~~~

:py:mod:`pyArchimate.bridge` runs :func:`~pyArchimate.view.layout.auto_route` or
:func:`~pyArchimate.view.layout.apply_layout` on views described in a JSON document, and
returns only the geometry that changed, in Archi's own coordinates: node bounds relative to
their parent, and Archi relative bendpoints. Each view is rebuilt exactly as pyArchimate
would read it from an ``.archimate`` file, so the result is the same as running the layout
on the saved model.

The format is versioned (``PROTOCOL_VERSION``, currently 1) and described by the JSON schema
``specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json``.

Command line
~~~~~~~~~~~~

.. code-block:: console

   $ python -m pyArchimate.bridge version
   {"pyarchimate_version": "2.5.0", "protocol": 1, "operations": ["route", "layout"]}
   $ python -m pyArchimate.bridge run < request.json > response.json

The same command is installed as ``pyarchimate-bridge``. ``run`` reads one request on
standard input and writes one response on standard output; log messages go to standard
error. Exit codes: ``0`` success (single views may still be ``failed``), ``2`` request
rejected, ``3`` internal error, ``64`` usage error.

Example
~~~~~~~

A request to route one view with two elements and one connection:

.. code-block:: python

   from pyArchimate.bridge import run_request

   response = run_request({
       "protocol": 1,
       "operation": "route",
       "views": [{
           "id": "view-1",
           "name": "Example",
           "nodes": [
               {"id": "n1", "kind": "element", "element_id": "e1", "element_type": "business-actor",
                "name": "Customer", "parent": None,
                "bounds": {"x": 40, "y": 40, "width": 120, "height": 55}},
               {"id": "n2", "kind": "element", "element_id": "e2", "element_type": "business-process",
                "name": "Place Order", "parent": None,
                "bounds": {"x": 300, "y": 200, "width": 120, "height": 55}},
           ],
           "connections": [
               {"id": "c1", "source": "n1", "target": "n2", "relationship_id": "r1",
                "relationship_type": "assignment-relationship", "bendpoints": []},
           ],
       }],
   })
   view = response["views"][0]
   view["status"]          # "updated"
   view["connections"]     # [{"id": "c1", "bendpoints": [{"startX": ..., ...}, ...]}]

Type names are jArchi's (``business-actor``, ``serving-relationship``). Node kinds are
``element``, ``group``, ``note`` and ``reference``.

Reference
~~~~~~~~~

.. automodule:: pyArchimate.bridge
   :members: run_request
   :no-index:

.. autodata:: pyArchimate.bridge.PROTOCOL_VERSION

Protocol types
--------------

.. automodule:: pyArchimate.bridge.protocol
   :members: BridgeRequest, Settings, ViewDescription, NodeDescription, ConnectionDescription,
             Bounds, Bendpoint, BridgeResponse, ViewResult, BridgeRequestError
   :no-index:
