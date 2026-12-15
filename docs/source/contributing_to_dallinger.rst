Releasing a new version of Dallinger
====================================

Cursor
------

In Cursor, run ``/release``. That applies
``.cursor/skills/release/SKILL.md``, which is the release process
(version bump, demo and test-experiment constraints, merge, tag, PyPI
and ghcr, GitHub Release, and the post-release alpha bump).

The numbered steps below are the manual release process.

1. After you've merged the changes you want into the ``master`` branch, start a new branch on
which to run the release version upgrade, e.g. ``release-9.8.1``. Update the CHANGE LOG if that hasn't
been done as part of feature branch work. The entry should link to the new version's
tree using: `https://github.com/dallinger/dallinger/tree/vMAJOR.MINOR.PATCH.`

We're using semantic versioning, so there are three parts to the version number.
when making a release you need to decide which parts should get bumped, which determines
which command you give to `bumpversion`. `major` is for breaking changes, `minor` for features,
`patch` for bug fixes.

Under normal circumstances, the ``master`` branch will have a version number
reflecting a `minor` increment over the previous release, plus a `a1` suffix
indicating that it includes unreleased ("alpha") changes, e.g. ``9.9.0a1``. If the release you're
making is indeed a `minor` release, then simply run::

    bumpversion release

This will remove the `a1` suffix, leaving the correct `minor` version increment.

If you have breaking changes and need to switch to a `major` release, then you
will need to first make that change, commit, and then issue the release increment
command::

    bumpversion major
    git commit -a -m "Switch to major release"
    bumpversion release
    git commit -a -m "Update versions for release"

If you need to switch to a `patch` release, you will instead need to
specify the version explicitly with the ``new-version`` option:, e.g.::

    bumpversion --new-version 9.8.1 patch
    git commit -a -m "Switch to patch release"

2. Push your branch.

3. Run `python3 scripts/update_experiments_constraints.py` to update the constraints.txt
files in the demos. The script sets each demo's `.python-version` to the Python version
in the root `Dockerfile`, the image deployed experiments run on, and compiles
constraints.txt for that version. It upgrades dependencies that are not part of
Dallinger's own lock, such as NLTK in the chatroom demos. Packages pinned by
Dallinger's dev requirements stay put. Commit the changes with::

    git add demos/dlgr/demos/*/constraints.txt demos/dlgr/demos/*/.python-version \
        tests/experiment/constraints.txt tests/experiment/.python-version
    git commit -m "Update demos' constraints"

4. Create a PR with the `release` label.

5. Merge this release with the commit "Release version MAJOR.MINOR.PATCH."

6. After that's merged, you'll want to tag the merge commit with ``git tag vMAJOR.MINOR.PATCH`` and do ``git push origin vMAJOR.MINOR.PATCH``. Pushing that tag runs ``.github/workflows/deploy.yml``, which publishes the package to PyPI and the images to ghcr. The images are also tagged ``latest`` if this is the highest ``X.Y.Z`` release.

7. At this point, **WAIT** to make sure the release is successful. If you prematurely
   increment versions again (see next step) and the release has problems, you'll
   find yourself in an unnecessarily confusing situation.

8. Once both PyPI and ghcr have published successfully, update your local
   ``master``::

       git checkout master && git pull --no-rebase --ff-only

   Check that it matches ``origin/master`` and the five version files show
   the just-published version. Bump to the next minor alpha::

       bumpversion minor --allow-dirty

   Restore ``## [Unreleased]`` at the top of ``CHANGELOG.md`` if missing.
   Stage the five version files and changelog, then review the diff::

       git add .bumpversion.cfg CHANGELOG.md dallinger/version.py \
           demos/requirements.txt demos/pyproject.toml pyproject.toml
       git diff --cached --check && git diff --cached

   If all five version files agree on the new alpha and the staged diff
   contains only the bump and changelog heading, commit and push as a
   repository admin::

       git commit -m "Bump version on master branch post-release" \
           && git push origin master

   This push starts normal ``master`` CI without a separate pull request.
   If ``master`` advanced, reapply the bump on the new tip and verify it again.
   Do not force-push. If branch protection blocks the push, use a pull request.

The new Dallinger release should now be published on PyPi (https://pypi.org/project/dallinger/).
