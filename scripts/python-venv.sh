flowforge_activate_venv() {
  local env_dir="${1:-.venv}"
  local -a python_cmd

  if python3 --version >/dev/null 2>&1; then
    python_cmd=(python3)
  elif python --version >/dev/null 2>&1; then
    python_cmd=(python)
  elif py -3 --version >/dev/null 2>&1; then
    python_cmd=(py -3)
  else
    echo "Python 3.11+ is required; install Python and make it available on PATH." >&2
    return 1
  fi

  if [[ ! -d "$env_dir" ]]; then
    "${python_cmd[@]}" -m venv "$env_dir"
  fi

  if [[ -f "$env_dir/bin/activate" ]]; then
    # shellcheck disable=SC1090
    source "$env_dir/bin/activate"
  elif [[ -f "$env_dir/Scripts/activate" ]]; then
    # shellcheck disable=SC1090
    source "$env_dir/Scripts/activate"
  else
    echo "Could not find a virtual environment activation script in $env_dir." >&2
    return 1
  fi
}
