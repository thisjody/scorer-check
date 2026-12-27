printf 'é%.0s' $(seq 3000); echo
awk '{s += $1} END {print s}' data/input.txt > sum.txt
wc -l < data/input.txt | tr -d ' ' > count.txt
