Using pyArchimate from Archi (jArchi)
=====================================

pyArchimate ships two jArchi scripts that run its auto-layout and auto-routing on views of
the model open in `Archi <https://www.archimatetool.com/>`_. New to them? Follow
:doc:`jarchi-getting-started` first: it installs everything and walks through an example
model. This page is the reference.

.. contents:: On this page
   :local:
   :depth: 1

How it works
------------

#. You select views in Archi and run **pyArchimate Auto-Route** or
   **pyArchimate Auto-Layout**.
#. The script writes the selected views (boxes, their positions and sizes, connections and
   their bendpoints) to a temporary JSON file and starts
   ``<python> -m pyArchimate.bridge run``.
#. pyArchimate rebuilds each view in memory, exactly as it would after reading your
   ``.archimate`` file, and runs :func:`~pyArchimate.view.layout.auto_route` or
   :func:`~pyArchimate.view.layout.apply_layout`.
#. It returns only what changed: new box positions (Auto-Layout) and new connection
   bendpoints.
#. The script applies them to the open model as one change, which one *Edit → Undo*
   reverts.

The result is the same as running pyArchimate on the saved file: the same boxes move to the
same places and the connections get the same bendpoints. Nothing else is touched: names,
documentation, properties, colours, fonts and the model content are never changed.

Requirements
------------

- Archi 5.8 or later, with the jArchi scripting plug-in 1.12 or later.
- Python 3.11 to 3.14 with pyArchimate 2.5.0 or later installed, in a dedicated virtual
  environment: the installer below creates it.
- macOS, Windows or Linux.

Installing the scripts
----------------------

An installer does the whole installation. It comes in two forms that behave the same:

- a stand-alone program attached to each `GitHub release
  <https://github.com/pyArchimate/pyArchimate/releases/latest>`_:
  ``pyArchimate-jArchi-installer-macos-….zip``, ``…-windows-x86_64.exe`` and
  ``…-linux-x86_64.tar.gz``. It is built from the script below with PyInstaller
  (``scripts/build_jarchi_installer.py``) and is not signed, so macOS and Windows ask for
  confirmation the first time (see :doc:`jarchi-getting-started`);
- the script ``scripts/jarchi/install.py`` of the repository, run with any Python 3:

  .. code-block:: console

     $ python3 scripts/jarchi/install.py

Both need a Python 3.11 to 3.14 on the machine: pyArchimate runs in it. The installer asks
for each choice, showing the default in brackets (*Enter* keeps it):

- the Python environment to create, or reuse, for pyArchimate (default
  ``~/.venvs/pyarchimate``); it installs or upgrades pyArchimate there with ``pip`` and
  checks that ``python -m pyArchimate.bridge version`` answers with protocol 1;
- when the environment does not exist yet, the Python that creates it: the one running the
  script if it is 3.11 to 3.14, else the newest such Python found (``py -3.x`` on Windows,
  ``python3.x`` and the python.org and Homebrew locations on macOS);
- Archi's scripts folder: the one set in jArchi's preferences, read from Archi's data
  folder, else jArchi's default ``~/Documents/Archi/scripts``.

It then copies the scripts into the sub-folder ``pyArchimate`` and writes the full path of
the environment's Python into ``PYTHON`` in ``pyarchimate-settings.js``. An existing
settings file is kept: only its ``PYTHON`` line changes, so running the installer again
updates pyArchimate and the scripts without losing your settings. The installer refuses to
write into a ``pyArchimate`` folder that is a link (for example to a git checkout).

.. list-table::
   :widths: 30 70
   :header-rows: 1

   * - Option
     - Meaning
   * - ``--yes``
     - Use the defaults, or the folders given below, without asking.
   * - ``--venv DIR``
     - The Python environment to create or reuse.
   * - ``--python PATH``
     - Use this Python, which already has pyArchimate, instead of an environment.
   * - ``--base-python PATH``
     - The Python 3.11 to 3.14 that creates the environment.
   * - ``--scripts-dir DIR``
     - Archi's scripts folder.
   * - ``--package SPEC``
     - What ``pip`` installs (default ``pyArchimate>=2.5``); a local folder or a wheel
       also works.

To install by hand, see :ref:`the manual steps <jarchi-install-by-hand>` of the
getting-started page. The folder ``scripts/jarchi`` holds:

.. list-table::
   :widths: 35 65
   :header-rows: 1

   * - File
     - Purpose
   * - ``pyArchimate Auto-Route.ajs``
     - Re-routes the connections; never moves a box.
   * - ``pyArchimate Auto-Layout.ajs``
     - Places the boxes by layer, then routes the connections.
   * - ``pyarchimate-settings.js``
     - Your settings: the only file you edit.
   * - ``lib/bridge.js``
     - Shared code used by both scripts.
   * - ``install.py``
     - The installer; it is not copied into Archi.

Settings
--------

All settings are in ``pyarchimate-settings.js``, which is read each time a script runs.

.. list-table::
   :widths: 22 15 63
   :header-rows: 1

   * - Setting
     - Default
     - Meaning
   * - ``PYTHON``
     - ``""``
     - Full path of the Python that has pyArchimate installed. When empty, the scripts try
       ``python3``, then ``py -3`` (Windows), then ``python``; Archi started from the Dock
       or the Start menu often does not find those, so set the full path. On Windows,
       double every backslash.
   * - ``TIMEOUT_SECONDS``
     - ``300``
     - Stop pyArchimate after this many seconds. Nothing is changed then.
   * - ``GRID_SIZE``
     - ``80``
     - Auto-Layout: size of the layout grid, 10 to 1000. Boxes are placed on this grid, so
       a bigger value leaves more space between them: with 120 × 55 boxes, 80 leaves a
       40 px gap and 120 a 120 px gap.
   * - ``LAYER_DIRECTION``
     - ``"vertical"``
     - Auto-Layout: ``"vertical"`` puts the Business layer at the top, ``"horizontal"``
       on the left.
   * - ``CROSSING_ORDERING``
     - ``true``
     - Auto-Layout: order the boxes inside each layer so that connected boxes line up and
       fewer connections cross. ``false`` keeps the order in which the elements come from
       the view (the layout of pyArchimate 2.5 and earlier).
   * - ``ROUTING``
     - ``{}``
     - Advanced routing options, for example ``{ node_clearance: 25 }``. Allowed keys:
       ``node_clearance``, ``min_segment_gap``, ``min_turn_segment``,
       ``reduce_crossings``, ``crossing_penalty``; see
       :class:`~pyArchimate.view.layout.RoutingConfig`. Auto-Layout routes with the
       default options and ignores this setting (it says so in the console).
   * - ``KEEP_TEMP_FILES``
     - ``false``
     - Keep the request and response files and print their paths in the console. Useful
       for bug reports.
   * - ``ASK_BEFORE_RUN``
     - ``false``
     - Auto-Layout asks for the grid size and the direction before each run.

Settings are checked before pyArchimate starts. A wrong value stops the run with a message
naming the setting, and nothing is changed.

Choosing what to process
------------------------

The scripts process the views you select:

- one or more views in the model tree;
- a folder: every view in it and in its sub-folders;
- the empty background of an open view: that view;
- boxes or connections in an open view: their view.

Each view is processed once, however it was selected. Sketch and canvas views are skipped
with a message: only ArchiMate views can be processed.

Reading the report
------------------

The *Scripts* console shows one line per view, then the same summary as the final dialog:

.. code-block:: text

   pyArchimate 2.5.0: layout on 2 view(s)...
     Application Cooperation View: note: 3 connections run close to other boxes (little free space around them)
   Application Cooperation View: updated (14 nodes, 32 connections)
   Business Process View: unchanged
   pyArchimate: 1 updated, 1 unchanged, 0 skipped, 0 failed (0.9 s)

.. list-table::
   :widths: 20 80
   :header-rows: 1

   * - Status
     - Meaning
   * - ``updated``
     - The view was changed; the counts say how many boxes and connections.
   * - ``unchanged``
     - pyArchimate found nothing to change.
   * - ``skipped``
     - The view was not processed, for the reason given (for example an empty view, or a
       view with no connection for Auto-Route).
   * - ``failed``
     - The view could not be processed or changed; the reason is given. Other views of
       the same run are not affected.

Lines starting with ``note:`` are information only. A connection listed as *left as drawn*
was not routed (see `Limits`_).

Undo
----

One run is one *Edit → Undo* entry (*Undo pyArchimate Auto-Route* or *Undo pyArchimate
Auto-Layout*), whatever the number of views. *Edit → Redo* re-applies it.

Troubleshooting
---------------

.. list-table::
   :widths: 40 60
   :header-rows: 1

   * - Message
     - What to do
   * - *pyArchimate could not be started. Tried: …*
     - Run the installer again, or set ``PYTHON`` to the full path of the Python that has
       pyArchimate installed. Print it with
       ``<python> -c "import sys; print(sys.executable)"``.
   * - *pyArchimate X found (bridge protocol …); protocol 1 (pyArchimate >= 2.5.0) is
       required*
     - Run the ``pip install -U pyArchimate`` command shown in the message.
   * - *pyArchimate did not finish in N s. Nothing was changed.*
     - Raise ``TIMEOUT_SECONDS``, or process fewer views per run. Routing a view of 500
       boxes can take about 100 s.
   * - *Invalid setting. Nothing was changed. …*
     - Fix the setting named in the message in ``pyarchimate-settings.js``.
   * - *Select a view or open one, then run the script again.*
     - Nothing usable was selected; see `Choosing what to process`_.
   * - *<view>: failed - the view could not be changed (…)*
     - Archi refused the change, for example because the model is locked by a
       collaboration plug-in. Use *Edit → Undo* to revert any part already applied.
   * - Anything else
     - Set ``KEEP_TEMP_FILES = true``, run again, and attach the files printed in the
       console to an issue on the `pyArchimate repository
       <https://github.com/pyArchimate/pyArchimate/issues>`_.

Limits
------

- **Connections that are not routed.** Connections drawn from a note or a group, and
  connections attached to another connection, are left as drawn and listed in the console.
- **Groups in Auto-Layout.** Elements inside a group, or nested inside another element,
  stay inside it at their place; the group, notes and references get their own row below
  the layers.
- **Archi waits.** Archi does not respond while pyArchimate runs. Most views take under a
  second; very large views can take a minute or more (see ``TIMEOUT_SECONDS``).
- **Read-only models.** jArchi cannot tell beforehand whether a model can be changed: a
  refused change is reported as ``failed`` (see `Troubleshooting`_).
- **Default box size.** A box that Archi stores with the default size (``-1``) is treated
  as 120 × 55, because the scripts cannot read Archi's default size preference.

For script authors
------------------

The scripts talk to pyArchimate through a small, versioned JSON protocol (protocol 1), so
other tools can use it too:

.. code-block:: console

   $ python -m pyArchimate.bridge version
   $ python -m pyArchimate.bridge run < request.json > response.json

``run`` reads one request on standard input and writes one response on standard output.
Exit codes: 0 success (some views may still be ``failed``), 2 request error
(``BAD_REQUEST``, ``PROTOCOL_MISMATCH``, ``INVALID_SETTING``), 3 internal error, 64 usage
error. The same is available in Python as :func:`pyArchimate.bridge.run_request`. The
request and response formats are described by the JSON schema
``specs/021-jarchi-layout-bridge/contracts/bridge-protocol.schema.json`` in the
repository.
