Getting Started in Archi (jArchi)
=================================

.. note::

   ℹ️ **For Archi users.** No Python knowledge is needed. In about 10 minutes you will
   tidy the connections of a view and rearrange a whole view, from inside Archi, with two
   scripts that use pyArchimate.

.. contents:: On this page
   :local:
   :depth: 1

What you will get
-----------------

Two scripts appear in Archi's *Scripts Manager*:

**pyArchimate Auto-Route** keeps every box where you put it and redraws the connections
with right angles, around the boxes.

.. list-table::
   :widths: 50 50
   :header-rows: 1

   * - Before
     - After Auto-Route
   * - .. image:: ../_static/jarchi/01-route-before.svg
          :alt: Straight connections crossing each other and passing behind boxes
     - .. image:: ../_static/jarchi/02-route-after.svg
          :alt: The same boxes, with right-angled connections that go around them

**pyArchimate Auto-Layout** places every box in rows by ArchiMate layer (Business at the
top, then Application, then Technology), then draws the connections.

.. list-table::
   :widths: 50 50
   :header-rows: 1

   * - Before
     - After Auto-Layout
   * - .. image:: ../_static/jarchi/03-layout-before.svg
          :alt: A pile of overlapping boxes
     - .. image:: ../_static/jarchi/04-layout-after.svg
          :alt: The same boxes in layer rows, with no overlap

Both scripts change only positions, sizes and connection paths. They never add, delete or
rename anything, and one *Edit → Undo* puts the view back as it was.

Check what you have
-------------------

1. **Archi 5.8 or later.** In Archi, open *Help → About Archi* (on macOS: *Archi → About
   Archi*) and read the version.
2. **The jArchi scripting plug-in, 1.12 or later.** If Archi has a *Scripts Manager* window
   (*Window → Scripts Manager*), jArchi is installed. If not, download it from the
   `jArchi page <https://www.archimatetool.com/plugins/>`_ and install it with
   *Help → Manage Plug-ins → Install New*, then restart Archi.
3. **Python 3.11 to 3.14.** Open a terminal (macOS: *Terminal*; Windows: *Command Prompt*;
   Linux: your usual terminal) and type the command for your system:

   - macOS and Linux: ``python3 --version``
   - Windows: ``py --version``

   If the command is not found, or prints a version lower than 3.11, install Python from
   `python.org <https://www.python.org/downloads/>`_. On Windows, tick *Add python.exe to
   PATH* in the installer.

   .. note::

      On macOS, ``python3`` may be Apple's own Python 3.9, which is too old. Install
      Python from python.org, then use ``python3.12`` (or the version you installed)
      instead of ``python3`` in the next step.

Install pyArchimate
-------------------

These commands create a private Python environment for pyArchimate in your home folder, so
nothing else on your computer is affected. Copy and paste the block for your system, one
line at a time.

**macOS and Linux**

.. code-block:: console

   $ python3 -m venv ~/.venvs/pyarchimate
   $ ~/.venvs/pyarchimate/bin/python -m pip install "pyArchimate>=2.5"
   $ ~/.venvs/pyarchimate/bin/python -m pyArchimate.bridge version

**Windows** (Command Prompt)

.. code-block:: console

   > py -3 -m venv %USERPROFILE%\.venvs\pyarchimate
   > %USERPROFILE%\.venvs\pyarchimate\Scripts\python.exe -m pip install "pyArchimate>=2.5"
   > %USERPROFILE%\.venvs\pyarchimate\Scripts\python.exe -m pyArchimate.bridge version

The last command checks the installation. It prints one line like this one (your version
number may be higher):

.. code-block:: text

   {"pyarchimate_version": "2.5.0", "protocol": 1, "operations": ["route", "layout"]}

You now need the **full path of this Python**, for the next step. Print it with:

- macOS and Linux: ``~/.venvs/pyarchimate/bin/python -c "import sys; print(sys.executable)"``
- Windows: ``%USERPROFILE%\.venvs\pyarchimate\Scripts\python.exe -c "import sys; print(sys.executable)"``

It looks like ``/Users/me/.venvs/pyarchimate/bin/python`` (macOS),
``/home/me/.venvs/pyarchimate/bin/python`` (Linux) or
``C:\Users\me\.venvs\pyarchimate\Scripts\python.exe`` (Windows). Copy it.

Install the two scripts
-----------------------

1. Get the scripts: on the `pyArchimate repository
   <https://github.com/pyArchimate/pyArchimate>`_, click *Code → Download ZIP*, unzip it,
   and find the folder ``scripts/jarchi``.
2. Find Archi's scripts folder: in Archi, open *Preferences* (macOS: *Archi → Settings*;
   Windows and Linux: *Edit → Preferences*), then *Scripting*. The *Scripts folder* field
   shows where it is.
3. Copy the whole ``jarchi`` folder into that scripts folder, and rename the copy
   ``pyArchimate``.
4. In the copied folder, open ``pyarchimate-settings.js`` with a text editor and paste
   the path from the previous section between the quotes of the ``PYTHON`` line:

   - macOS: ``var PYTHON = "/Users/me/.venvs/pyarchimate/bin/python";``
   - Linux: ``var PYTHON = "/home/me/.venvs/pyarchimate/bin/python";``
   - Windows: ``var PYTHON = "C:\\Users\\me\\.venvs\\pyarchimate\\Scripts\\python.exe";``

   On Windows, write every backslash twice, as shown. Save the file.
5. In Archi, open the *Scripts Manager* (*Window → Scripts Manager*) and click *Refresh*.
   The folder *pyArchimate* shows two scripts: **pyArchimate Auto-Layout** and
   **pyArchimate Auto-Route**.

.. Screenshots of the Scripts Manager and of the settings file are added by task T046.

Example 1 – tidy the connections of a view
------------------------------------------

1. Download the example model :download:`getting-started.archimate
   <../../examples/jarchi/getting-started.archimate>` and open it in Archi
   (*File → Open*).
2. In the model tree, open *Views* and double-click **1 – Tidy my connections**. The boxes
   are well placed, but the connections are straight lines that cross each other and pass
   behind boxes.
3. Click an empty area of the view, so that the view itself is selected.
4. In the *Scripts Manager*, double-click **pyArchimate Auto-Route**.
5. After a second, a dialog summarises the run, and the *Scripts* console shows:

   .. code-block:: text

      pyArchimate 2.5.0: route on 1 view(s)...
      1 – Tidy my connections: updated (0 nodes, 19 connections)
      pyArchimate: 1 updated, 0 unchanged, 0 skipped, 0 failed (0.3 s)

   "0 nodes" means that no box moved; all 19 connections were redrawn.
6. Compare the view with the *After Auto-Route* image at the top of this page.
7. Use *Edit → Undo pyArchimate Auto-Route* to see the view as it was, and *Edit → Redo*
   to get the tidy version back. One Undo always reverts the whole run.

Example 2 – arrange a whole view
--------------------------------

1. Open the view **2 – Arrange this mess**: the boxes are piled up near the top-left
   corner.
2. Select the view, then double-click **pyArchimate Auto-Layout** in the *Scripts Manager*.
3. The console shows:

   .. code-block:: text

      pyArchimate 2.5.0: layout on 1 view(s)...
        2 – Arrange this mess: note: 6 connections run close to other boxes (little free space around them)
      2 – Arrange this mess: updated (13 nodes, 19 connections)
      pyArchimate: 1 updated, 0 unchanged, 0 skipped, 0 failed (0.4 s)

   A *note* is information only: the view was updated.
4. Look at the result:

   - the elements are in rows: Business, then Application, then Technology;
   - *Web Shop* and *Mobile App* are still inside the *Sales Channels* group: elements
     inside a group or another element stay inside it, and keep their place in it;
   - the group itself, and the note, are placed in their own row below the layers;
   - nothing was added or deleted.

5. As before, *Edit → Undo pyArchimate Auto-Layout* reverts everything in one step.

Make it yours
-------------

- **Your own views.** Select one of your views and run either script. Work on a copy of
  your model the first time.
- **Several views at once.** Select several views in the model tree, or a folder of
  views, then run a script. Each view is processed and reported on its own line; the
  whole run is still one Undo.
- **More space between boxes (Auto-Layout).** In ``pyarchimate-settings.js``, set
  ``GRID_SIZE``. The default is 80; a bigger value leaves more space. With
  ``var GRID_SIZE = 120;`` example 2 becomes:

  .. image:: ../_static/jarchi/05-layout-grid-120.svg
     :alt: Example 2 laid out with a grid size of 120
     :width: 70%

- **Layers from left to right (Auto-Layout).** Set ``var LAYER_DIRECTION = "horizontal";``.
- **Choose each time.** Set ``var ASK_BEFORE_RUN = true;``: Auto-Layout then asks for the
  grid size and the direction before each run.

The settings file is read each time a script runs: save it, and run the script again.

If something goes wrong
-----------------------

.. list-table::
   :widths: 40 60
   :header-rows: 1

   * - Message
     - What to do
   * - *pyArchimate could not be started* (Python not found)
     - Check the ``PYTHON`` line in ``pyarchimate-settings.js``: it must be the full path
       printed in `Install pyArchimate`_. Archi does not see the ``PATH`` of your
       terminal, so a short name such as ``python3`` often fails.
   * - *pyArchimate 2.4.1 found (bridge protocol …); protocol 1 (pyArchimate >= 2.5.0) is
       required*
     - Your pyArchimate is too old. Run the command shown in the message, which updates
       it (``… -m pip install -U pyArchimate``).
   * - *pyArchimate did not finish in 300 s. Nothing was changed.*
     - Very large views take longer: a view of 500 boxes can need about 100 s. Raise
       ``TIMEOUT_SECONDS`` or process fewer views per run.

In every failure case, the model is left unchanged. For other messages and the full list
of settings, see the :doc:`complete guide <jarchi>`.
