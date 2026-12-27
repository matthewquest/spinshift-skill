"""Exercise layout inheritance with synthetic editable text, no sample deck."""

import io
import sys
import unittest
from zipfile import ZipFile

from test_motion import SCRIPTS, SECOND, R

sys.path.insert(0, str(SCRIPTS))
import motion as m
from text_layout import materialize

P, A, X = m.P, m.A, m.X
BOX = '<a:xfrm><a:off x="9525" y="0"/><a:ext cx="952500" cy="190500"/></a:xfrm>'
SLOT = '<p:ph type="body" idx="2"/>'


def shape(text, box="", slot=SLOT):
    return X.fromstring(f"""
        <p:sp xmlns:p="{m.NS["p"]}" xmlns:a="{m.NS["a"]}">
          <p:nvSpPr><p:cNvPr id="5" name="Caption"/><p:cNvSpPr/>
            <p:nvPr>{slot}</p:nvPr></p:nvSpPr>
          <p:spPr>{box}</p:spPr><p:txBody>{text}</p:txBody>
        </p:sp>""")


class TestTextLayout(unittest.TestCase):
    def setUp(self):
        z = self.z = ZipFile(io.BytesIO(), "w")
        self.addCleanup(z.close)
        z.writestr(
            "ppt/slides/_rels/slide2.xml.rels",
            f'<Relationships><Relationship Type="{R}/slideLayout" '
            'Target="../slideLayouts/l.xml"/></Relationships>',
        )
        layout = shape(
            """
            <a:bodyPr lIns="0" tIns="19" anchor="t"><a:noAutofit/></a:bodyPr>
            <a:lstStyle><a:lvl1pPr algn="l"><a:buNone/><a:defRPr sz="2100">
              <a:solidFill><a:srgbClr val="AABBCC"/></a:solidFill>
              <a:latin typeface="Sample"/><a:ea typeface="CJK"/>
            </a:defRPr></a:lvl1pPr></a:lstStyle>
            <a:p><a:r><a:t>Prompt</a:t></a:r></a:p>""",
            BOX,
        )
        z.writestr(
            "ppt/slideLayouts/l.xml",
            f'<p:sldLayout xmlns:p="{m.NS["p"]}"><p:cSld><p:spTree>'
            f"{X.tostring(layout, encoding='unicode')}</p:spTree></p:cSld></p:sldLayout>",
        )

    def test_slot_and_run_overrides(self):
        self.z.writestr(
            "ppt/slideLayouts/_rels/l.xml.rels",
            f'<Relationships><Relationship Type="{R}/slideMaster" '
            'Target="/ppt/slideMasters/m.xml"/></Relationships>',
        )
        self.z.writestr(
            "ppt/slideMasters/m.xml",
            f"""<p:sldMaster xmlns:p="{m.NS["p"]}" xmlns:a="{m.NS["a"]}">
            <p:txStyles><p:bodyStyle><a:lvl1pPr marL="342900" indent="-342900">
              <a:buChar char="•"/><a:defRPr i="1" sz="1000"/>
            </a:lvl1pPr></p:bodyStyle></p:txStyles></p:sldMaster>""",
        )
        obj = shape("""
            <a:bodyPr tIns="3"/><a:lstStyle/><a:p><a:r><a:t>One</a:t></a:r>
            <a:r><a:rPr b="1"><a:latin typeface="Custom"/></a:rPr><a:t>二</a:t></a:r></a:p>""")
        node = obj.find(".//" + P + "cNvPr")
        materialize(self.z, SECOND, node)
        self.assertEqual(m.view(node)["box"], [1, 0, 100, 20])
        self.assertIsNone(obj.find(".//" + P + "ph"))
        self.assertEqual(obj.find(".//" + P + "cNvSpPr").get("txBox"), "1")
        body = obj.find(".//" + A + "bodyPr")
        self.assertEqual((body.get("lIns"), body.get("tIns")), ("0", "3"))
        self.assertIsNotNone(body.find(A + "noAutofit"))
        p = obj.find(".//" + A + "pPr")
        self.assertEqual((p.get("marL"), p.get("indent")), ("0", "0"))
        first, second = obj.iter(A + "rPr")
        self.assertEqual(first.find(A + "latin").get("typeface"), "Sample")
        self.assertEqual(second.find(A + "latin").get("typeface"), "Custom")
        self.assertEqual(second.find(A + "ea").get("typeface"), "CJK")
        self.assertEqual(second.find(".//" + A + "srgbClr").get("val"), "AABBCC")
        self.assertEqual(
            (second.get("sz"), second.get("b"), second.get("i")), ("2100", "1", "1")
        )
        self.assertEqual([e.text for e in obj.iter(A + "t")], ["One", "二"])

    def test_authored_indents_and_bullets_survive(self):
        for bullet in ("", '<a:buChar char="•"/>'):
            obj = shape(f"""<a:bodyPr/><a:p><a:pPr marL="42" indent="-30">
                          {bullet}</a:pPr><a:r><a:t>Item</a:t></a:r></a:p>""")
            materialize(self.z, SECOND, obj.find(".//" + P + "cNvPr"))
            p = obj.find(".//" + A + "pPr")
            self.assertEqual((p.get("marL"), p.get("indent")), ("42", "-30"))
            self.assertEqual(p.find(A + "buNone") is None, bool(bullet))
            self.assertEqual(p.find(A + "buChar") is not None, bool(bullet))

    def test_standalone_unchanged_and_missing_slot_fails_atomically(self):
        for slot in ("", '<p:ph idx="8"/>'):
            obj = shape("<a:bodyPr/><a:p><a:r><a:t>Text</a:t></a:r></a:p>", BOX, slot)
            before = X.tostring(obj)
            node = obj.find(".//" + P + "cNvPr")
            if slot:
                with self.assertRaisesRegex(ValueError, "placeholder 8"):
                    materialize(self.z, SECOND, node)
            else:
                materialize(self.z, SECOND, node)
            self.assertEqual(X.tostring(obj), before)

    def test_incomplete_resolution_keeps_placeholder(self):
        for level, box, message in [(1, "", "font"), (0, "<a:xfrm/>", "geometry")]:
            obj = shape(
                f'<a:p><a:pPr lvl="{level}"/><a:r><a:t>Text</a:t></a:r></a:p>', box
            )
            before = X.tostring(obj)
            with self.assertRaisesRegex(ValueError, message):
                materialize(self.z, SECOND, obj.find(".//" + P + "cNvPr"))
            self.assertEqual(X.tostring(obj), before)
