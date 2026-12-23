import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vnmoney import amount_to_words


class T(unittest.TestCase):
    def test_cases(self):
        cases = {
            150000: "một trăm năm mươi nghìn",
            5000: "năm nghìn",
            1500000: "một triệu năm trăm nghìn",
            25000: "hai mươi lăm nghìn",
            500: "năm trăm",
            1000: "một nghìn",
            1005: "một nghìn không trăm lẻ năm",
            1000000: "một triệu",
            21000: "hai mươi mốt nghìn",
            2000000000: "hai tỷ",
            0: "không",
        }
        for n, want in cases.items():
            self.assertEqual(amount_to_words(n), want, n)


if __name__ == "__main__":
    unittest.main()
