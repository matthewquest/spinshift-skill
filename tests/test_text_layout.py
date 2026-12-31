"""Exercise layout inheritance with synthetic editable text, no sample deck."""

import io
import sys
import unittest
from zipfile import ZipFile

from test_motion import SCRIPTS, SECOND, R

sys.path.insert(0, str(SCRIPTS))
import motion as m
from continuity import relfile
from text_layout import inherited_box, materialize, visible_text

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

    def test_footer_uses_master_footer_instead_of_body(self):
        slot = '<p:ph type="ftr" idx="2"/>'
        with ZipFile(io.BytesIO(), "w") as z:
            for part, target, kind, shapes in (
                (SECOND, "layout.xml", "slideLayout", [shape("", "", slot)]),
                (
                    "layout.xml",
                    "master.xml",
                    "slideMaster",
                    [
                        shape("", BOX),
                        shape("", BOX.replace('y="0"', 'y="95250"'), slot),
                    ],
                ),
            ):
                z.writestr(
                    relfile(part),
                    f'<Relationships><Relationship Type="{R}/{kind}" '
                    f'Target="/{target}"/></Relationships>',
                )
                tree = X.Element(P + "spTree")
                tree.extend(shapes)
                root = X.Element(P + "cSld")
                root.append(tree)
                z.writestr(target, X.tostring(root))
            obj = shape("<a:p/>", "", slot)
            node = obj.find(".//" + P + "cNvPr")
            self.assertEqual(inherited_box(z, SECOND, node), [1, 10, 100, 20])

    def test_transparent_defaults_and_explicit_visible_run(self):
        obj = shape("""
            <a:lstStyle><a:lvl2pPr><a:defRPr><a:solidFill>
              <a:srgbClr val="000000"><a:alpha val="0"/></a:srgbClr>
            </a:solidFill></a:defRPr></a:lvl2pPr></a:lstStyle>
            <a:p><a:pPr lvl="1"/><a:r><a:t>Hidden</a:t></a:r>
              <a:r><a:rPr><a:solidFill><a:srgbClr val="222222"/></a:solidFill></a:rPr>
                <a:t> </a:t></a:r></a:p>""")
        self.assertFalse(visible_text(obj))
        obj.findall(".//" + A + "t")[-1].text = "Visible"
        self.assertTrue(visible_text(obj))

    def test_gradient_needs_at_least_one_visible_stop(self):
        obj = shape("""
            <a:p><a:r><a:rPr><a:gradFill><a:gsLst>
              <a:gs pos="0"><a:srgbClr val="112233"><a:alpha val="0"/></a:srgbClr></a:gs>
              <a:gs pos="100000"><a:srgbClr val="445566"><a:alpha val="0"/></a:srgbClr></a:gs>
            </a:gsLst></a:gradFill></a:rPr><a:t>Title</a:t></a:r></a:p>""")
        self.assertFalse(visible_text(obj))
        obj.find(".//" + A + "alpha").set("val", "100000")
        self.assertTrue(visible_text(obj))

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
