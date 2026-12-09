"""按错误编号查「哪个测试守着它」—— pytest 挂了之后的第一站。"""
import pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests import err_registry as R

def main() -> int:
    args = sys.argv[1:]
    if not args:
        for err, info in sorted(R.ERR_TO_TESTS.items()):
            print(f"{err}  {info['问题']}")
            for t in info["tests"]:
                print(f"    {t}")
        print(f"\n共 {len(R.ERR_TO_TESTS)} 条错误由 pytest 守着")
        return 0
    for q in args:
        hits = {e: i for e, i in R.ERR_TO_TESTS.items() if q in e}
        if not hits:
            print(f"{q}: 没登记"); continue
        for e, i in hits.items():
            print(f"{e}  {i['问题']}")
            for t in i["tests"]:
                print(f"    pytest {t}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
