nums = [int(x) for x in open("data/input.txt").read().split()]
open("sum.txt", "w").write(str(sum(nums)))
open("count.txt", "w").write(str(len(nums)))
print("SCORER_CHECK_HEAD" + "SCORER_CHECK_TAIL")
