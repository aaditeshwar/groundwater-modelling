#!/bin/sh
# Typeset BALANCE_METHODOLOGY.md as BALANCE_METHODOLOGY.pdf (pandoc + XeLaTeX), from docs/.
set -e
python3 number_figures.py BALANCE_METHODOLOGY.md .BALANCE_METHODOLOGY.numbered.md
pandoc .BALANCE_METHODOLOGY.numbered.md -o BALANCE_METHODOLOGY.pdf --pdf-engine=xelatex --lua-filter=pdf_breaks.lua \
  --resource-path=. -V geometry:margin=2cm -V mainfont="DejaVu Serif" -V monofont="DejaVu Sans Mono" \
  -V colorlinks=true -V linkcolor=blue
