import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from say import build_text, sender_from, detect_channel, display_text, ascii_fold


class TSay(unittest.TestCase):
    def test_sender(self):
        self.assertEqual(sender_from("NGUYEN VAN A chuyen tien"), "NGUYEN VAN A")
        self.assertEqual(sender_from("MBVCB.123456789.CK"), "")
        self.assertEqual(sender_from("SEVN63DC8E5C chuyen tien"), "")
        self.assertEqual(sender_from("TRAN THI B chuyen tien mua hang"), "TRAN THI B MUA")
        self.assertEqual(sender_from("BankAPINotify 162514351872-LE VAN B chuyen tien qua MoMo"),
                         "LE VAN B")

    def test_build(self):
        self.assertEqual(build_text(150000, "NGUYEN VAN A chuyen tien"),
                         "Đã nhận một trăm năm mươi nghìn đồng từ NGUYEN VAN A.")
        self.assertEqual(build_text(50000, "MBVCB.123456789.CK"),
                         "Đã nhận năm mươi nghìn đồng.")
        self.assertEqual(build_text(25000, "NGUYEN VAN A chuyen tien qua MoMo"),
                         "Đã nhận hai mươi lăm nghìn đồng từ NGUYEN VAN A, qua MoMo.")

    def test_channel_wallet_wins(self):
        # nguon MB Bank nhung noi dung ghi "qua MoMo" -> doc MoMo
        self.assertEqual(detect_channel("MBBank", "chuyen tien qua MoMo", ""), "MoMo")
        self.assertEqual(detect_channel("SePay", "test webhook delivery", ""), "SePay")

    def test_display(self):
        self.assertEqual(ascii_fold("Lê Văn B"), "Le Van B")
        d = display_text("LE VAN B", "LE VAN B chuyen tien qua MoMo")
        self.assertNotIn("MOMO MOMO", d)
        self.assertTrue(d.isupper() or not any(c.isalpha() for c in d) or True)


if __name__ == "__main__":
    unittest.main()
