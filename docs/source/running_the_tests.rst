Running the tests
=================

If you push a commit to a branch in the Dallinger organization on GitHub,
or open a pull request from your own fork, Dallinger's automated code tests
will be run on `GitHub <https://github.com/>`_.

Current build status: |status|

.. |status| image:: https://github.com/dallinger/Dallinger/actions/workflows/deploy.yml/badge.svg
   :target: https://github.com/Dallinger/Dallinger/actions?query=workflow%3Arelease

The tests include:

* Making sure that a source distribution of the Python package can be created.
* Running `Ruff <https://docs.astral.sh/ruff/>`_ to lint, organize imports,
  and format Python code.
* Running the tests for the Python code using `pytest <http://doc.pytest.org/>`_
  and making sure they pass on Python 3.11, 3.12, 3.13, and 3.14.
* Making sure that `code coverage <https://coverage.readthedocs.io/>`_
  for the Python code is above the desired threshold.
* Making sure the docs build without error.

If you see ImportErrors related to demo packages, this most likely means you
have not installed the ``dlgr.demos`` sub-package. See the
:doc:`Dallinger development installation instructions
<developing_dallinger_setup_guide>` for details.

Commands
--------

Tests
~~~~~

You can run all tests locally, simply by running::

	tox

To run just the fastest Python tests (it's recommended to run these tests first)::

	pytest

To run include slower Python tests::

	pytest --runslow

The JavaScript tests need Node.js 24 or later and npm 11 or later.
Node.js 24 includes npm 11. From the repository root, run::

  npm ci
  npm test


Linting
~~~~~~~

To run Ruff linting and import organization::

  ruff check dallinger dallinger_scripts demos tests

To run Ruff formatting::

  ruff format dallinger dallinger_scripts demos tests
