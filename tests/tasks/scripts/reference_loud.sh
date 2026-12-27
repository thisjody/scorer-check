head -c 65536 /dev/zero | tr '\0' x
awk '{s += $1} END {print s}' data/input.txt > sum.txt
wc -l < data/input.txt | tr -d ' ' > count.txt
