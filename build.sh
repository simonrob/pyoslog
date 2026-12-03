#!/bin/bash
set -Eeuo pipefail

# This script is used for local building and testing. Release builds and testing (across multiple Python versions) are
# handled by GitHub actions, which also uploads to PyPI. Pushing a version tag (e.g., v1.3.0) publishes a release.
#
# Usage of this script (requires homebrew, and `brew install pyenv, pyenv-virtualenv` plus any other python
# dependencies, such as `xz`):
#   ./build.sh setup   install each of the `python_versions` below with pyenv, and create a virtualenv for each (named
#                      pyoslogNN - e.g., pyoslog314 for Python 3.14), skipping any existing virtualenvs
#   ./build.sh         build and test with the newest Python version that has an existing virtualenv
#   ./build.sh 3.12    build and test with a specific Python version
#   ./build.sh all     build and test with every Python version that has a virtualenv
#
# note: for 100% test coverage, building must take place on macOS 12 or later, and debug logging must be enabled for all
# log objects:
# > sudo log config --mode 'level:debug' --subsystem 'ac.robinson.pyoslog'
# > sudo log config --mode 'level:debug'
# (the system mode can be restored to default afterwards via: `sudo log config --mode 'level:default'`)

python_versions=(3.6 3.7 3.8 3.9 3.10 3.11 3.12 3.13 3.14 3.15)

if ! command -v pyenv > /dev/null; then
  echo 'Error: pyenv is required (see the instructions at the top of this script)'
  exit 1
fi
venv_root="$(pyenv root)/versions"

if [ "${1:-}" == 'setup' ]; then
  if ! pyenv virtualenv --version > /dev/null 2>&1; then
    echo 'Error: pyenv-virtualenv is required (see the instructions at the top of this script)'
    exit 1
  fi
  failed=()
  for v in "${python_versions[@]}"; do
    name="pyoslog${v//./}"
    if [ -d "$venv_root/$name" ]; then
      printf 'Virtualenv %s already exists - skipping\n' "$name"
      continue
    fi
    printf '\nCreating virtualenv %s (Python %s)…\n' "$name" "$v"
    if ! (pyenv install --skip-existing "$v" && pyenv virtualenv "$(pyenv latest "$v")" "$name"); then
      failed+=("$v")
    fi
  done
  if [ ${#failed[@]} -gt 0 ]; then
    printf '\nWarning: unable to set up Python %s (see the errors above)\n' "${failed[*]}"
    exit 1
  fi
  printf '\nSetup complete - run "./build.sh all" to check with each version\n'
  exit 0
fi

# select the Python versions to check with
case "${1:-}" in
  all)
    versions=("${python_versions[@]}")
    ;;
  '')
    versions=()
    for ((n = ${#python_versions[@]} - 1; n >= 0; n--)); do
      if [ -x "$venv_root/pyoslog${python_versions[n]//./}/bin/python" ]; then
        versions=("${python_versions[n]}")
        break
      fi
    done
    if [ ${#versions[@]} -eq 0 ]; then
      echo 'Error: no virtualenvs found - run "./build.sh setup" to create them'
      exit 1
    fi
    ;;
  *)
    versions=("$1")
    ;;
esac

available=()
for v in "${versions[@]}"; do
  if [ -x "$venv_root/pyoslog${v//./}/bin/python" ]; then
    available+=("$v")
  else
    printf 'Warning: skipping Python %s - virtualenv not found (run "./build.sh setup" to create it)\n' "$v"
  fi
done
if [ ${#available[@]} -eq 0 ]; then
  echo 'Error: no matching virtualenvs found - run "./build.sh setup" to create them'
  exit 1
fi

module=${PWD##*/} # get module name - relies on directory name == module name
module=${module:-/}

rm -rf build
rm -rf dist

original_path="$PATH"
for v in "${available[@]}"; do
  venv="$venv_root/pyoslog${v//./}"
  python_binary="$venv/bin/python"

  # equivalent to, e.g., `pyenv activate pyoslog314`, so that any other tools (e.g., sphinx-build) are also in the venv
  export VIRTUAL_ENV="$venv"
  export PATH="$venv/bin:$original_path"
  full_version=$("$python_binary" -c 'import platform; print(platform.python_version())')
  printf "\nBuilding %s with Python %s (%s)\n" "$module" "$full_version" "$venv"

  printf "\nPreparing environment for %s…\n" "$module"
  "$python_binary" -m pip install --quiet --upgrade pip
  "$python_binary" -m pip install --quiet setuptools build twine packaging importlib_metadata coverage mypy
  "$python_binary" -m pip install --quiet --force-reinstall . # install pyoslog itself (for tests)

  printf '\nType checking %s…\n' "$module"
  "$python_binary" -m mypy pyoslog

  printf '\nRunning tests and checking coverage for %s…\n' "$module"
  # separated from other installations because it will fail on unsupported (older) platforms so we can't read their logs
  "$python_binary" -m pip install --quiet pyobjc-framework-OSLog || echo 'Warning: unable to install pyobjc-framework-OSLog'
  # note re: test output - we selectively skip tests where they need a macOS version above our minimum
  # in environments we can't test (e.g., no OSLog framework) we don't care if coverage fails
  # --source is needed to measure the installed package (by default, coverage ignores anything in site-packages), and
  # __version__.py is omitted because it is only used when packaging
  (cd tests && "$python_binary" -m coverage run --source pyoslog --omit '*/__version__.py' -m unittest)
  (cd tests && "$python_binary" -m coverage html) || echo 'Warning: unable to generate the coverage report'

  if [ "$v" == '3.6' ]; then
    printf '\nSkipping documentation for Python %s (the documentation dependencies do not support it)\n' "$v"
  else
    printf '\nBuilding documentation for %s…\n' "$module"
    "$python_binary" -m pip install --quiet -r docs/requirements.txt
    (cd docs && SPHINXOPTS=-q make clean html)
  fi

  # note: wheels built here are tagged with the macOS version this Python was compiled for (e.g., macosx_NN_0), so are
  # for local testing only - the GitHub Actions workflow builds the release wheels
  printf '\nBuilding source and wheel distributions for %s…\n' "$module"
  "$python_binary" -m build

  printf '\nValidating %s packages…\n' "$module"
  "$python_binary" -m twine check dist/*
done
