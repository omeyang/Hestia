"""运行：python3 -m unittest discover -s tests -v。测试数据全部为虚构。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import video_work as vw  # noqa: E402

VIDEO_HEADERS = ["序号", "作品名称", "作品 URL", "作品归类", "作品作者", "作者 URL"]
SEC_UID = "MS4wLjABAAAAMy_30IuhpuMt4asNyb-LvjsGOotNobCQjaRkGhLQ01T1GPmu8bfGAY0Et_3qhKMx"


def make_xlsx(path, rows, formula_row=None):
    """生成最小 XLSX 夹具，走真实 OOXML 分支；公式仅用于读表拒绝测试。"""
    with ZipFile(path, "w") as archive:
        archive.writestr("xl/workbook.xml",
                         '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                         '<sheets><sheet name="测试" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr("xl/_rels/workbook.xml.rels",
                         '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                         '<Relationship Id="rId1" Target="/xl/worksheets/sheet1.xml"/></Relationships>')
        content = []
        for number, row in enumerate(rows, 1):
            cells = []
            for index, value in enumerate(row):
                address = f"{chr(65 + index)}{number}"
                if value is None:
                    continue
                if formula_row == number and index == 2:
                    cells.append(f'<c r="{address}"><f>1+1</f><v>2</v></c>')
                else:
                    cells.append(f'<c r="{address}" t="inlineStr"><is><t>{escape(str(value))}</t></is></c>')
            content.append(f'<row r="{number}">{"".join(cells)}</row>')
        archive.writestr("xl/worksheets/sheet1.xml",
                         '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                         '<sheetData>' + ''.join(content) + '</sheetData></worksheet>')


def video_row(serial, title, vid, author=None, category=None, author_url=None):
    return [str(serial), title, f"https://www.douyin.com/video/{vid}",
            category, author, author_url or f"https://www.douyin.com/user/{SEC_UID}"]


class UrlTests(unittest.TestCase):
    def test_video_url_normalization(self):
        self.assertEqual(vw.canonical_video_url("https://douyin.com/video/123456789/?a=1#x"),
                         "https://www.douyin.com/video/123456789")
        for bad in (None, "https://evil.com/video/1", "https://www.douyin.com/user/1",
                    "http://douyin.com/video/1", "https://www.douyin.com/video/abc"):
            self.assertIsNone(vw.canonical_video_url(bad))

    def test_user_url_accepts_sec_uid_charset(self):
        self.assertEqual(vw.canonical_user_url(f"https://www.douyin.com/user/{SEC_UID}/"),
                         f"https://www.douyin.com/user/{SEC_UID}")
        self.assertIsNone(vw.canonical_user_url("https://www.douyin.com/video/123"))


class IngestTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.workdir = self.root / "work"

    def tearDown(self):
        self._tmp.cleanup()

    def _ingest(self, rows, authors=None):
        vids = self.root / "videos.xlsx"
        make_xlsx(vids, [VIDEO_HEADERS] + rows)
        result = vw.ingest(str(vids), str(authors) if authors else None, str(self.workdir))
        return vids, result

    def test_dedup_and_invalid_url(self):
        vids, result = self._ingest([
            video_row(1, "标题A", 100),
            video_row(2, "标题A", 100, author="作者"),
            video_row(3, "标题B", 200),
            video_row(4, "坏链接", None),
        ])
        self.assertEqual(result["unique_videos"], 2)
        self.assertEqual(len(result["warnings"]), 1)
        ledger = vw.load_ledger(self.workdir)
        entry = ledger["videos"]["https://www.douyin.com/video/100"]
        self.assertEqual(len(entry["duplicates"]), 1)
        self.assertEqual(entry["status"], "pending")

    def test_reingest_is_idempotent_and_preserves_status(self):
        vids, _ = self._ingest([video_row(1, "标题A", 100)])
        ledger = vw.load_ledger(self.workdir)
        url = "https://www.douyin.com/video/100"
        ledger["videos"][url]["status"] = "analyzed"
        vw.save_ledger(ledger, self.workdir)

        result = vw.ingest(str(vids), None, str(self.workdir))
        self.assertEqual(result["unique_videos"], 1)
        ledger2 = vw.load_ledger(self.workdir)
        self.assertEqual(ledger2["videos"][url]["status"], "analyzed")
        self.assertEqual(len(ledger2["videos"][url]["duplicates"]), 0)

    def test_formula_rejected(self):
        vids = self.root / "f.xlsx"
        make_xlsx(vids, [VIDEO_HEADERS, video_row(1, "标题", 100)], formula_row=2)
        with self.assertRaises(ValueError):
            vw.read_simple_xlsx(vids)


class BatchAndRecordTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.workdir = self.root / "work"
        vids = self.root / "videos.xlsx"
        rows = [video_row(i, f"标题{i}", 1000 + i, author=f"作者{i}",
                          category="装修-总览流程与避坑") for i in range(1, 4)]
        make_xlsx(vids, [VIDEO_HEADERS] + rows)
        vw.ingest(str(vids), None, str(self.workdir))

    def tearDown(self):
        self._tmp.cleanup()

    def _filled_record(self, vid, status="analyzed", classification="renovation"):
        return {
            "schema": vw.RECORD_SCHEMA,
            "video_id": str(vid),
            "url": f"https://www.douyin.com/video/{vid}",
            "title": f"标题{vid - 1000}",
            "status": status,
            "classification": {"status": classification, "value": classification,
                               "basis": "已观看：视频讲XX做法", "reviewed_on": "2026-12-23T00:00:00+00:00"},
            "obtained": {"method": "human+model", "watched_range": {"start": "0:00", "end": "1:20", "notes": None},
                         "key_timestamps": [{"time": "0:12", "label": "开场"}]},
            "extraction": {"tool_or_model": "合成测试", "prompt_version": "v0", "processed_on": "2026-12-23"},
            "stages": ["B3"],
            "quotes": [{"id": "q1", "time": "0:12", "role": "作者", "text": "原话", "context": "演示", "faithfulness": "verbatim"}],
            "frames": [],
            "practices": [{"id": "p1", "stage": "B3", "topic": "回路", "method": "做法", "conditions": "条件", "cautions": "注意", "verification": "pending"}],
            "pending_verifications": [{"id": "pv1", "question": "待核实", "status": "pending"}],
            "standards_mentioned": [{"name": "住宅装饰装修工程施工规范", "number": "GB 50327", "version": "2001", "quote_time": "0:45", "original_quote": "视频原话"}],
            "gaps": [],
            "notes": None,
        }

    def test_batch_resume(self):
        created = vw.create_skeletons(vw.load_ledger(self.workdir), self.workdir, limit=2)
        self.assertEqual(len(created), 2)
        ledger = vw.load_ledger(self.workdir)
        pending = vw.next_batch(ledger, limit=10)
        self.assertEqual(len(pending), 1)  # 剩余 1 条待处理
        inprogress = vw.next_batch(ledger, limit=10, statuses=("in_progress",))
        self.assertEqual(len(inprogress), 2)

    def test_skeleton_does_not_overwrite(self):
        vw.create_skeletons(vw.load_ledger(self.workdir), self.workdir, limit=1)
        path = vw.records_dir(self.workdir) / "1001.json"
        original = json.loads(path.read_text())
        original["notes"] = "人工已回填部分"
        path.write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")
        # 再次 skeleton 不会重建已存在的 1001，只会处理下一条。
        vw.create_skeletons(vw.load_ledger(self.workdir), self.workdir, limit=1)
        self.assertEqual(json.loads(path.read_text())["notes"], "人工已回填部分")

    def test_apply_validation_and_standard_dedup(self):
        vw.create_skeletons(vw.load_ledger(self.workdir), self.workdir, limit=2)
        ledger = vw.load_ledger(self.workdir)
        standards = vw.load_standards(self.workdir)

        # 1) 拒绝未知视频
        ok, msg, _ = vw.apply_record(ledger, standards, self._filled_record(9999), self.workdir)
        self.assertFalse(ok)
        # 2) 拒绝缺少 watched_range
        bad = self._filled_record(1001)
        bad["obtained"] = None
        ok, msg, _ = vw.apply_record(ledger, standards, bad, self.workdir)
        self.assertFalse(ok)
        # 3) 拒绝未核验分类
        bad2 = self._filled_record(1001)
        bad2["classification"]["status"] = "unverified"
        ok, msg, _ = vw.apply_record(ledger, standards, bad2, self.workdir)
        self.assertFalse(ok)
        # 4) 成功导入，国标卡去重
        ok, msg, _ = vw.apply_record(ledger, standards, self._filled_record(1001), self.workdir)
        self.assertTrue(ok, msg)
        key = vw.standard_key("住宅装饰装修工程施工规范", "GB 50327", "2001")
        self.assertIn(key, standards["standards"])
        # 第二条视频提到同一国标，mentioned_by 应累计
        rec2 = self._filled_record(1002)
        ok, msg, _ = vw.apply_record(ledger, standards, rec2, self.workdir)
        self.assertTrue(ok, msg)
        self.assertEqual(sorted(standards["standards"][key]["mentioned_by"]), ["1001", "1002"])
        self.assertEqual(ledger["videos"]["https://www.douyin.com/video/1001"]["status"], "analyzed")

    def test_mark_requires_reason_for_skip(self):
        ledger = vw.load_ledger(self.workdir)
        ok, msg, _ = vw.mark_status(ledger, self.workdir, "1001", "skip_non_renovation", "")
        self.assertFalse(ok)
        ok, msg, _ = vw.mark_status(ledger, self.workdir, "1001", "skip_non_renovation", "已观看：内容是育儿，非装修")
        self.assertTrue(ok, msg)
        self.assertEqual(ledger["videos"]["https://www.douyin.com/video/1001"]["classification"]["status"],
                         "non_renovation")

    def test_report_counts_and_pending_standards(self):
        vw.create_skeletons(vw.load_ledger(self.workdir), self.workdir, limit=1)
        ledger = vw.load_ledger(self.workdir)
        standards = vw.load_standards(self.workdir)
        vw.apply_record(ledger, standards, self._filled_record(1001), self.workdir)
        rep = vw.report(ledger, standards, self.workdir)
        self.assertEqual(rep["total"], 3)
        self.assertEqual(rep["by_status"]["analyzed"], 1)
        self.assertEqual(rep["coverage"]["with_watch_range"], 1)
        self.assertEqual(rep["standards"]["pending"], 1)


if __name__ == "__main__":
    unittest.main()
