#!/bin/bash
# Motion design skills for Claude Code, pinned to audited commits. Never blocks; never overwrites.
S="$HOME/.claude/skills"; D=$(mktemp -d); mkdir -p "$S"
get() { # owner/repo commit skills-dir
  t="$D/${1##*/}"; git init -q "$t" && git -C "$t" remote add origin "https://github.com/$1.git"
  git -C "$t" sparse-checkout set "$3" && git -C "$t" fetch -q --depth 1 --filter=blob:none origin "$2" \
    && git -C "$t" checkout -q FETCH_HEAD || { echo "motion-skills: $1 failed"; return; }
  for s in "$t/$3"/*/; do n=$(basename "$s"); [ "$n" = media-use ] && continue
    [ -f "$s/SKILL.md" ] && [ ! -e "$S/$n" ] && cp -R "$s" "$S/$n"; done
}
get krisyangdev/motionboard c9bbe62473529adf0c346b231f41a233806c04d6 skills
get iart-ai/motion-design-skills b85e50c4cef5ff17aa2187a10d49d2dae9226c74 skills
get NovusEdge/motion-lab 1dc25fbfdd787bab6dd0906038b679216c4c2892 skills
get greensock/gsap-skills aed9cfd3277740755f6bfc1155c7aa645403b760 skills
get Lother13501350/launchflim-skills 9274ed8af8fa0c9b376efaf9157f3d466165b686 skills
get heygen-com/hyperframes ca7744fd14c3d2ac246f9ddfa6e3e2c6af0df9ef skills
get remotion-dev/remotion a70758cfe05a555269096a48ae4b50862599286e packages/skills/skills
# Global art direction: add once, keep any existing CLAUDE.md content
get marimo93120/marimo93120 602d057658c570853744b65cbef0ec10ad6fcda2 motion-config
M="$D/marimo93120/motion-config/CLAUDE.md"; C="$HOME/.claude/CLAUDE.md"
if [ -f "$M" ] && ! grep -qs "motion-direction:v1" "$C"; then
  [ -s "$C" ] && printf '\n' >> "$C"; cat "$M" >> "$C"; fi
command -v potrace >/dev/null || apt-get install -y -qq potrace >/dev/null 2>&1 || true
command -v hyperframes >/dev/null || npm i -g -s hyperframes@0.10.23 >/dev/null 2>&1 || true
rm -rf "$D"; echo "motion-skills: $(ls "$S" | wc -l) skills in $S"; exit 0
