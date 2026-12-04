"""ShieldLab home page: the product overview and workspace chooser.

Presentation only. Every figure shown here is either a user-facing input from
``examples/pet_uptake_representative.json`` or a published validation result
reproduced by ``tests/``; nothing here is computed.
"""

from __future__ import annotations

from html import escape

import streamlit as st

from . import i18n
from .design_system import inject_styles, render_sidebar_footer
from .product_shell import render_sidebar


ROOM_PAGE = "pages/1_Room_Designer.py"
BARRIER_PAGE = "pages/0_Barrier_Assessment.py"
DRAW_PAGE = "pages/2_Draw_and_Survey.py"


_COPY = {
    "en": {
        "eyebrow": "Photon shielding · design & verification",
        "h1_a": "Every barrier. Every opening.",
        "h1_b": "Every number cited.",
        "lede": (
            "ShieldLab checks the dose through each wall, door, window and duct of a "
            "medical radiation room against your design goal, and says plainly when a "
            "result needs a qualified reviewer."
        ),
        "cta_room": "Design a room",
        "cta_barrier": "Check one barrier",
        "cta_draw": "Draw & survey a room",
        "example": "Illustrative example",
        "room_name": "PET uptake room — representative",
        "check_mode": "Check mode",
        "paths": "Paths",
        "decision": "Decision",
        "review_required": "REVIEW REQUIRED",
        "duct_reason": (
            "Duct streaming is a screening-tier result and needs independent review "
            "before sign-off."
        ),
        "p_n_wall": "N wall · Control room",
        "p_n_window": "N window",
        "p_e_wall": "E wall · Public corridor",
        "p_e_door": "E door",
        "p_e_duct": "E duct",
        "p_s_wall": "S wall · Uptake room 2",
        "p_w_wall": "W wall · Outdoor",
        "source": "Source",
        "patients": "Patients / week",
        "residence": "Residence",
        "engines": "Engines",
        "engines_v": "Analytical + surrogate",
        "plan_label": (
            "Room plan, 4.0 by 3.5 metres, F-18 source at the centre, east duct "
            "path highlighted for review."
        ),
        "v1_label": "IAEA SRS 47 · Co-60 primary",
        "v1_note": "concrete — published report: ",
        "v2_label": "NRC RG 8.39 · I-131 Example 2",
        "v2_note": "released-patient dose — published report: ",
        "v3_label": "Modalities covered",
        "v3_unit": " modalities",
        "v3_note": (
            "Radiography, CT, dental, fluoro, mammo, angio, Co-60 / 4–24 MV, "
            "I-131, Tc-99m, F-18, Lu-177"
        ),
        "s1": "01 — Workspaces",
        "s1_h": "Start with one wall, or the whole room.",
        "s1_p": (
            "Both workspaces lead with the decision, then the margin, the evidence and "
            "the next action."
        ),
        "barrier_h": "Barrier Assessment",
        "barrier_p": (
            "Stack lead, concrete, barite, steel, gypsum, brick or glass. Get "
            "transmitted primary, scatter and leakage, the required and preferred "
            "thickness, and lead/concrete equivalents."
        ),
        "barrier_li": (
            "Archer broad-beam and TVL models",
            "Alternatives ranked by thickness, cost and areal mass",
            "One-page PDF summary and full HTML audit report",
        ),
        "room_h": "Room Designer",
        "room_p": (
            "Four walls, adjacent areas and occupancy, source position, doors, "
            "windows, ducts and mazes. Design mode suggests thicknesses; Check mode "
            "verifies a declared build."
        ),
        "room_li": (
            "Live plan with a status on every path",
            "Analytical engine beside a Monte Carlo–trained surrogate with 95% intervals",
            "PDF, Excel, regulatory HTML and project JSON",
        ),
        "s2": "02 — Honest results",
        "s2_h": "Four answers. Never a quiet green.",
        "s2_p": (
            "Narrow margins, confidence bounds that cross the goal, out-of-domain "
            "geometry and screening-tier ducts are raised before any export. Each "
            "state has a word and a shape, so it survives grayscale print and "
            "colour-vision deficiency."
        ),
        "st_pass": "PASS",
        "st_pass_p": (
            "Every evaluated path meets its goal with no review trigger. Shown with "
            "the critical dose and its margin."
        ),
        "st_review": "REVIEW REQUIRED",
        "st_review_p": (
            "The estimate may pass, but margin, uncertainty or model scope stops an "
            "unqualified pass. Reasons and next action listed."
        ),
        "st_fail": "FAIL",
        "st_fail_p": (
            "At least one path exceeds its goal. Failed paths, dose versus goal and "
            "the corrective build come first."
        ),
        "st_ne": "NOT EVALUATED",
        "st_ne_p": (
            "No defensible number from the available model. ShieldLab says what is "
            "missing — often a full Monte Carlo run."
        ),
        "s3": "03 — Methods",
        "s3_h": "The formalisms regulators already accept.",
        "th_mod": "Modality",
        "th_model": "Transmission model",
        "th_src": "Source",
        "m_rows": (
            ("Diagnostic X-ray, fluoro, mammo, dental, angio", "Archer broad-beam", "NCRP 147 · B.1, C.1"),
            ("CT", "DLP-normalised scatter, Archer fit", "NCRP 147 §5.5 · SFDA NDRLs"),
            ("LINAC / Co-60", "TVL₁ / TVLₑ", "IAEA SRS 47 · T4, 5, 8, 11"),
            ("I-131, Tc-99m, F-18, Lu-177", "Broad-beam TVL / HVL", "AAPM TG-108 · Oumano 2025"),
        ),
        "s4": "04 — Bilingual",
        "s4_h": "English and العربية, without losing a value.",
        "s4_p": (
            "Switch language at any step. Values, units and project state never "
            "reset, and units stay left-to-right inside Arabic text."
        ),
        "s5": "05 — Safety & scope",
        "s5_h": "What ShieldLab is — and isn't.",
        "scope": (
            (
                "Decision support, not sign-off",
                "Final construction designs need review and sign-off by a qualified "
                "Radiation Safety Officer or medical physicist.",
            ),
            (
                "Photons only",
                "LINAC photoneutron design above 10 MV is outside the supported scope.",
            ),
            (
                "Costs are estimates",
                "The cost roll-up covers solid walls; doors, windows, ducts and mazes "
                "are not included.",
            ),
        ),
        "cta_h": "Open the sample PET uptake room.",
        "cta_p": (
            "Load examples/pet_uptake_representative.json in the Room Designer, switch "
            "to Check mode and follow the duct path from plan to review package."
        ),
    },
    "ar": {
        "eyebrow": "تدريع الفوتونات · التصميم والتحقق",
        "h1_a": "كل حاجز. كل فتحة.",
        "h1_b": "وكل رقم موثّق بمرجعه.",
        "lede": (
            "يتحقق ShieldLab من الجرعة النافذة عبر كل جدار وباب ونافذة ومجرى تهوية في "
            "غرف الإشعاع الطبي مقارنةً بهدف التصميم، ويبيّن بوضوح متى تحتاج النتيجة إلى "
            "مراجعة خبير مؤهل."
        ),
        "cta_room": "صمّم غرفة",
        "cta_barrier": "تحقق من حاجز واحد",
        "cta_draw": "ارسم واحسب المسح",
        "example": "مثال توضيحي",
        "room_name": "غرفة امتصاص PET — نموذج تمثيلي",
        "check_mode": "وضع التحقق",
        "paths": "المسارات",
        "decision": "القرار",
        "review_required": "تتطلب مراجعة",
        "duct_reason": (
            "نتيجة تسرّب مجرى التهوية من مستوى الفحص الأولي وتحتاج إلى مراجعة مستقلة "
            "قبل الاعتماد."
        ),
        "p_n_wall": "الجدار الشمالي · غرفة التحكم",
        "p_n_window": "النافذة الشمالية",
        "p_e_wall": "الجدار الشرقي · ممر عام",
        "p_e_door": "الباب الشرقي",
        "p_e_duct": "مجرى التهوية الشرقي",
        "p_s_wall": "الجدار الجنوبي · غرفة امتصاص 2",
        "p_w_wall": "الجدار الغربي · منطقة خارجية",
        "source": "المصدر",
        "patients": "المرضى / أسبوع",
        "residence": "مدة البقاء",
        "engines": "المحركات",
        "engines_v": "تحليلي + بديل",
        "plan_label": (
            "مخطط الغرفة 4.0 × 3.5 م، مصدر F-18 في المركز، ومسار مجرى التهوية الشرقي "
            "مُعلَّم للمراجعة."
        ),
        "v1_label": "IAEA SRS 47 · حاجز أولي Co-60",
        "v1_note": "خرسانة — القيمة المنشورة: ",
        "v2_label": "NRC RG 8.39 · I-131 المثال 2",
        "v2_note": "جرعة المريض المُخرَّج — القيمة المنشورة: ",
        "v3_label": "الأنماط المدعومة",
        "v3_unit": " نمطًا",
        "v3_note": (
            "التصوير الشعاعي، CT، الأسنان، التنظير، الماموغرافي، القسطرة، "
            "Co-60 / 4–24 MV، I-131، Tc-99m، F-18، Lu-177"
        ),
        "s1": "01 — مساحات العمل",
        "s1_h": "ابدأ بجدار واحد، أو بالغرفة كاملة.",
        "s1_p": "تبدأ مساحتا العمل بالقرار، ثم الهامش، ثم الأدلة، ثم الإجراء التالي.",
        "barrier_h": "تقييم الحاجز",
        "barrier_p": (
            "ركّب طبقات من الرصاص أو الخرسانة أو الباريت أو الفولاذ أو الجبس أو الطوب "
            "أو الزجاج، واحصل على الإشعاع الأولي والمتشتت والمتسرب النافذ، والسماكة "
            "المطلوبة والمفضلة، والمكافئ الرصاصي والخرساني."
        ),
        "barrier_li": (
            "نماذج Archer للحزمة العريضة وTVL",
            "بدائل مرتبة حسب السماكة والتكلفة والكتلة السطحية",
            "ملخص PDF من صفحة واحدة وتقرير تدقيق HTML كامل",
        ),
        "room_h": "مصمم غرفة التدريع",
        "room_p": (
            "أربعة جدران، والمناطق المجاورة وإشغالها، وموضع المصدر، والأبواب والنوافذ "
            "ومجاري التهوية والمتاهات. وضع التصميم يقترح السماكات، ووضع التحقق يراجع "
            "البناء المُعلن."
        ),
        "room_li": (
            "مخطط حي يُظهر حالة كل مسار",
            "محرك تحليلي إلى جانب نموذج بديل مدرَّب على مونت كارلو بفواصل ثقة 95%",
            "تصدير PDF وExcel وHTML تنظيمي وملف مشروع JSON",
        ),
        "s2": "02 — نتائج صادقة",
        "s2_h": "أربع إجابات، ولا أخضر صامت أبدًا.",
        "s2_p": (
            "الهوامش الضيقة، وحدود الثقة التي تتجاوز الهدف، والهندسة خارج النطاق، "
            "ونتائج مجاري التهوية الأولية، كلها تُعرض قبل أي تصدير. لكل حالة كلمة وشكل، "
            "فتبقى واضحة في الطباعة الرمادية ولدى ضعف تمييز الألوان."
        ),
        "st_pass": "مقبول",
        "st_pass_p": "كل المسارات المقيّمة تحقق هدفها دون أي سبب للمراجعة، مع عرض الجرعة الحرجة وهامشها.",
        "st_review": "تتطلب مراجعة",
        "st_review_p": (
            "قد تنجح القيمة التقديرية، لكن الهامش أو عدم اليقين أو نطاق النموذج يمنع "
            "القبول غير المشروط. تُذكر الأسباب والإجراء التالي."
        ),
        "st_fail": "مرفوض",
        "st_fail_p": "مسار واحد على الأقل يتجاوز هدفه. تظهر المسارات الفاشلة والجرعة مقابل الهدف والبناء التصحيحي أولًا.",
        "st_ne": "غير مُقيَّم",
        "st_ne_p": "لا يعطي النموذج المتاح رقمًا يمكن الدفاع عنه، ويوضح ShieldLab ما ينقص — وغالبًا محاكاة مونت كارلو كاملة.",
        "s3": "03 — المنهجية",
        "s3_h": "الصيغ التي تعتمدها الجهات الرقابية أصلًا.",
        "th_mod": "النمط",
        "th_model": "نموذج النفاذية",
        "th_src": "المرجع",
        "m_rows": (
            ("الأشعة التشخيصية، التنظير، الماموغرافي، الأسنان، القسطرة", "Archer للحزمة العريضة", "NCRP 147 · B.1, C.1"),
            ("CT", "تشتت مُعاير بـ DLP، ملاءمة Archer", "NCRP 147 §5.5 · SFDA NDRLs"),
            ("LINAC / Co-60", "TVL₁ / TVLₑ", "IAEA SRS 47 · T4, 5, 8, 11"),
            ("I-131، Tc-99m، F-18، Lu-177", "TVL / HVL للحزمة العريضة", "AAPM TG-108 · Oumano 2025"),
        ),
        "s4": "04 — ثنائي اللغة",
        "s4_h": "العربية والإنجليزية، دون فقدان أي قيمة.",
        "s4_p": (
            "بدّل اللغة في أي خطوة؛ فلا تُعاد القيم أو الوحدات أو حالة المشروع، وتبقى "
            "الوحدات من اليسار إلى اليمين داخل النص العربي."
        ),
        "s5": "05 — السلامة والنطاق",
        "s5_h": "ما هو ShieldLab — وما ليس هو.",
        "scope": (
            (
                "دعم للقرار، لا اعتماد نهائي",
                "تتطلب تصاميم البناء النهائية مراجعة واعتماد مسؤول وقاية إشعاعية مؤهل أو "
                "فيزيائي طبي.",
            ),
            ("الفوتونات فقط", "تصميم النيوترونات الضوئية للمعجلات فوق 10 MV خارج النطاق المدعوم."),
            (
                "التكاليف تقديرية",
                "يشمل تجميع التكلفة الجدران المصمتة فقط؛ ولا يشمل الأبواب والنوافذ ومجاري "
                "التهوية والمتاهات.",
            ),
        ),
        "cta_h": "افتح غرفة امتصاص PET النموذجية.",
        "cta_p": (
            "حمّل الملف examples/pet_uptake_representative.json في مصمم الغرفة، وانتقل "
            "إلى وضع التحقق، وتتبّع مسار مجرى التهوية من المخطط حتى حزمة المراجعة."
        ),
    },
}


_CSS = """
<style>
.slh{color:#102A43}
.slh *{box-sizing:border-box}
.slh .num,.slh bdi.num{font-family:var(--sl-font-mono);font-variant-numeric:tabular-nums;white-space:nowrap;direction:ltr;unicode-bidi:isolate}
.slh-grid{background-color:#F5F7FA;background-image:linear-gradient(#E1E8EF 1px,transparent 1px),linear-gradient(90deg,#E1E8EF 1px,transparent 1px);background-size:40px 40px}
.slh-dark{background-color:#0B1F33;background-image:linear-gradient(#16304A 1px,transparent 1px),linear-gradient(90deg,#16304A 1px,transparent 1px);background-size:40px 40px;color:#FFFFFF}
.slh-hero{border:1px solid #D9E2EC;border-radius:18px;padding:clamp(28px,5vw,64px) clamp(20px,4vw,56px) 28px}
.slh-eyebrow{display:flex;align-items:center;gap:12px;font-family:var(--sl-font-mono);font-size:14px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:#0B7285}
.slh-bars{display:inline-flex;height:22px}.slh-bars i{display:block}
.slh h1{margin:20px 0 0;font-size:clamp(40px,6vw,80px);line-height:1.0;font-weight:700;letter-spacing:-.035em;color:#102A43!important}
.slh h1 .slh-accent{color:#0B7285!important}
.slh [data-testid="stHeaderActionElements"]{display:none}
.slh-lede{margin:22px 0 0!important;max-width:640px;font-size:19px!important;line-height:1.55;color:#334E68}
.slh-label{font-family:var(--sl-font-mono);font-size:14px;font-weight:600;color:#0B7285}
.slh[dir="rtl"] .slh-eyebrow,.slh[dir="rtl"] .slh-label,.slh-proof[dir="rtl"] .k{font-family:var(--sl-font-arabic);letter-spacing:0;text-transform:none;font-size:15px}
.slh h2{margin:12px 0 0;font-size:clamp(30px,3.6vw,48px);line-height:1.08;letter-spacing:-.03em;color:inherit}
.slh-sec{padding:clamp(48px,7vw,96px) 0 0}
.slh-intro{margin:14px 0 0!important;max-width:760px;font-size:18px!important;line-height:1.55;color:#334E68}
.slh-window{margin-top:36px;background:#FFFFFF;border:1px solid #BCCCDC;border-radius:14px;box-shadow:0 24px 60px rgba(16,42,67,.14);overflow:hidden}
.slh-wbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px 16px;padding:14px 20px;border-bottom:1px solid #D9E2EC;background:#F8FAFC;font-size:16px;font-weight:600}
.slh-chip{font-size:13px;font-weight:500;color:#52606D;padding:4px 10px;border:1px solid #D9E2EC;border-radius:4px;background:#FFFFFF;margin-inline-start:8px}
.slh-wbody{display:flex;flex-wrap:wrap}
.slh-col{flex:1 1 260px;min-width:0;padding:20px;display:flex;flex-direction:column;gap:4px}
.slh-col+.slh-col{border-inline-start:1px solid #D9E2EC}
.slh-plan{flex:999 1 440px;min-width:0;padding:20px;display:flex;align-items:center;justify-content:center;border-inline-start:1px solid #D9E2EC}
.slh-plan svg{width:100%;max-width:640px;height:auto}
.slh-colh{font-size:13px;font-weight:600;color:#52606D;letter-spacing:.06em;text-transform:uppercase;margin-bottom:8px}
.slh-row{display:flex;justify-content:space-between;gap:8px;padding:10px 0;border-bottom:1px solid #EEF1F4;font-size:14px}
.slh-row .num{color:#486581}
.slh-row.flag{padding:10px;margin:0 -10px;border-radius:6px;background:#FFF4D6;border:1.5px solid #D69E2E;font-weight:600;color:#5C3D00}
.slh-row.flag .num{color:#5C3D00}
.slh-row.flag span:first-child{display:flex;align-items:center;gap:6px}
.slh-kv{display:flex;justify-content:space-between;gap:8px;font-size:14px;color:#334E68;padding:3px 0}
.slh-kv b{font-weight:500;color:#102A43}
.slh-state{border-radius:8px;padding:16px;display:flex;flex-direction:column;gap:8px;margin-bottom:12px}
.slh-state strong{display:flex;align-items:center;gap:8px;letter-spacing:.04em}
.slh-state.review{border:2px solid #B7791F;background:#FFF4D6;color:#4A3500}
.slh-state.review strong{color:#5C3D00}
.slh-proof{margin-top:28px;border-radius:16px;background:#102A43;color:#FFFFFF;padding:40px clamp(20px,4vw,48px);display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:32px}
.slh-proof div{display:flex;flex-direction:column;gap:8px}
.slh-proof .k{font-family:var(--sl-font-mono);font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:#9BD8DE}
.slh-proof .v{font-size:clamp(44px,4.5vw,60px);font-weight:500;letter-spacing:-.02em;line-height:1.05}
.slh-proof .v small{font-size:24px;color:#9FB3C8}
.slh-proof .n{font-size:15px;line-height:1.5;color:#BCCCDC}
.slh-card{border-radius:14px;overflow:hidden;display:flex;flex-direction:column;height:100%}
.slh-card.light{background:#FFFFFF;border:1px solid #D9E2EC}
.slh-card.navy{background:#102A43;color:#FFFFFF}
.slh-art{height:170px;display:flex;align-items:center;justify-content:center}
.slh-card.light .slh-art{border-bottom:1px solid #D9E2EC}
.slh-cbody{padding:28px 28px 8px;display:flex;flex-direction:column;gap:14px}
.slh-cbody h3{margin:0;font-size:26px;letter-spacing:-.01em;color:inherit}
.slh-cbody p,.slh-cbody li{font-size:16px;line-height:1.6;color:#334E68;margin:0}
.slh-card.navy .slh-cbody p,.slh-card.navy .slh-cbody li{color:#D9E2EC}
.slh-cbody ul{margin:0;padding-inline-start:20px}
.slh-ladder{margin-top:36px;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));border:1px solid #D9E2EC;border-radius:14px;overflow:hidden;background:#FFFFFF}
.slh-ladder>div{padding:26px;display:flex;flex-direction:column;gap:12px;border-top:6px solid}
.slh-ladder strong{display:flex;align-items:center;gap:10px;font-size:18px;letter-spacing:.04em}
.slh-ladder p{margin:0;font-size:15px;line-height:1.6;color:#334E68}
.slh-table{margin-top:32px;overflow-x:auto;border:1px solid #D9E2EC;border-radius:14px;background:#FFFFFF}
.slh-table table{width:100%;border-collapse:collapse;min-width:640px;font-size:16px}
.slh-table th{padding:16px 24px;text-align:start;font-size:13px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:#52606D;border-bottom:1px solid #D9E2EC;background:#FFFFFF}
.slh-table td{padding:18px 24px;border-bottom:1px solid #EEF1F4;color:#102A43}
.slh-table tr:last-child td{border-bottom:0}
.slh-table td:first-child{font-weight:600}
.slh-table td.src{font-family:var(--sl-font-mono);font-size:14px;color:#0B7285;white-space:nowrap}
.slh-bi{margin-top:clamp(48px,7vw,96px);border-radius:18px;padding:clamp(32px,5vw,64px);display:flex;flex-wrap:wrap;gap:40px;align-items:center}
.slh-bi>div{flex:1 1 380px;min-width:0}
.slh-bi .slh-intro{color:#D9E2EC}
.slh-bi .slh-label{color:#9BD8DE}
.slh-pair{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.slh-pair>div{background:#FFFFFF;color:#102A43;border-radius:12px;padding:20px;display:flex;flex-direction:column;gap:8px;font-size:15px}
.slh-pair small{font-size:13px;color:#52606D}
.slh-scope{margin-top:28px;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:16px}
.slh-scope>div{background:#FFFFFF;border:1px solid #D9E2EC;border-radius:12px;padding:24px;font-size:15px;line-height:1.6;color:#334E68}
.slh-scope strong{display:block;margin-bottom:6px;font-size:17px;color:#102A43}
.slh-final{margin-top:clamp(40px,6vw,72px);background:#102A43;color:#FFFFFF;border-radius:16px;overflow:hidden;display:flex;flex-wrap:wrap}
.slh-final>div:first-child{flex:999 1 420px;min-width:0;padding:clamp(28px,4vw,48px)}
.slh-final p{margin:14px 0 0;font-size:17px;line-height:1.55;color:#D9E2EC}
.slh-final code{font-family:var(--sl-font-mono);font-size:14px;color:#9BD8DE;background:transparent}
.slh-stripes{flex:1 1 200px;display:flex;min-height:140px}.slh-stripes i{display:block}
[class*="st-key-slh_cta"] a[data-testid="stPageLink-NavLink"]{min-height:50px;border-radius:8px;padding:0 20px;justify-content:center;border:1.5px solid #102A43;background:#FFFFFF}
[class*="st-key-slh_cta"] a[data-testid="stPageLink-NavLink"] p{font-size:16px;font-weight:600;color:#102A43}
[class*="st-key-slh_cta_primary"] a[data-testid="stPageLink-NavLink"]{background:#102A43}
[class*="st-key-slh_cta_primary"] a[data-testid="stPageLink-NavLink"] p,
[class*="st-key-slh_cta_primary"] a[data-testid="stPageLink-NavLink"] span{color:#FFFFFF}
[class*="st-key-slh_cta"] a[data-testid="stPageLink-NavLink"]:hover{border-color:#0B7285}
[class*="st-key-slh_cta"] a[data-testid="stPageLink-NavLink"]:focus-visible{outline:3px solid #0B7285;outline-offset:2px}
</style>
"""


_WARN_ICON = (
    '<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="#5C3D00" '
    'stroke-width="2.4" aria-hidden="true"><path d="M12 3 2 21h20L12 3Z"></path>'
    '<path d="M12 10v5M12 18v.01"></path></svg>'
)
_STATUS_ICONS = {
    "pass": '<circle cx="12" cy="12" r="9"></circle><path d="m8 12 3 3 5-6"></path>',
    "review": '<path d="M12 3 2 21h20L12 3Z"></path><path d="M12 10v5M12 18v.01"></path>',
    "fail": '<rect x="4" y="4" width="16" height="16" rx="2"></rect><path d="m9 9 6 6M15 9l-6 6"></path>',
    "ne": '<circle cx="12" cy="12" r="9" stroke-dasharray="3 3"></circle><path d="M8 12h8"></path>',
}

_PLAN_SVG = """
<svg viewBox="0 0 560 380" role="img" aria-label="{label}" direction="ltr">
<defs><pattern id="slh-hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="7" stroke="#486581" stroke-width="2.5"></line></pattern></defs>
<rect x="120" y="70" width="320" height="250" fill="#102A43"></rect>
<g fill="none"><circle cx="280" cy="195" r="150" stroke="#0B7285" stroke-opacity=".35"></circle><circle cx="280" cy="195" r="110" stroke="#0B7285" stroke-opacity=".55"></circle><circle cx="280" cy="195" r="70" stroke="#9BD8DE" stroke-opacity=".6"></circle><circle cx="280" cy="195" r="36" stroke="#9BD8DE" stroke-width="1.5"></circle></g>
<rect x="108" y="58" width="344" height="12" fill="url(#slh-hatch)" stroke="#9FB3C8"></rect>
<rect x="440" y="70" width="12" height="250" fill="url(#slh-hatch)" stroke="#9FB3C8"></rect>
<rect x="108" y="320" width="344" height="12" fill="url(#slh-hatch)" stroke="#9FB3C8"></rect>
<rect x="116" y="70" width="4" height="250" fill="#9FB3C8"></rect>
<rect x="240" y="55" width="80" height="18" fill="#9BD8DE"></rect>
<rect x="437" y="110" width="18" height="70" fill="#F5F7FA"></rect>
<line x1="280" y1="195" x2="438" y2="258" stroke="#F6C343" stroke-width="2.5" stroke-dasharray="7 6"></line>
<circle cx="446" cy="260" r="11" fill="#F6C343"></circle><circle cx="280" cy="195" r="11" fill="#9BD8DE"></circle>
<g font-family="ui-monospace, monospace" font-size="13" fill="#F5F7FA" text-anchor="middle">
<text x="280" y="244">F-18 · 555 MBq</text>
<text x="280" y="36">N · T = 1</text>
<text x="280" y="360">S · T = 0.5</text>
<text x="62" y="200">W · T = 0.025</text>
<text x="462" y="200" text-anchor="start" font-size="12">E · T = 0.125</text>
<text x="500" y="290" fill="#F6C343">duct</text>
<text x="200" y="308" fill="#9FB3C8">4.0 × 3.5 × 3.0 m</text>
</g>
</svg>
"""


def _html(markup: str) -> None:
    """Render trusted, static markup.

    ``st.html`` sanitises with an HTML-only profile that strips inline SVG, so the
    home page uses Markdown's raw-HTML path, as the sidebar brand mark does. The
    markup is collapsed onto one line so that no blank line or indentation can
    end the HTML block and turn the rest into Markdown.
    """
    st.markdown(
        " ".join(line.strip() for line in markup.splitlines() if line.strip()),
        unsafe_allow_html=True,
    )


def _num(value: str) -> str:
    return f'<bdi class="num" dir="ltr">{escape(value)}</bdi>'


def _status_icon(kind: str, color: str, size: int = 26) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="{color}" stroke-width="2.4" aria-hidden="true">{_STATUS_ICONS[kind]}</svg>'
    )


def _hero_html(c: dict, attrs: str) -> str:
    return f"""
    <section class="slh slh-hero slh-grid" {attrs}>
      <div class="slh-eyebrow"><span class="slh-bars" aria-hidden="true"><i style="width:10px;background:#102A43"></i><i style="width:6px;background:#0B7285"></i><i style="width:4px;background:#9BD8DE"></i></span>{escape(c["eyebrow"])}</div>
      <div id="shieldlab-main" tabindex="-1"></div><h1>{escape(c["h1_a"])}<br><span class="slh-accent">{escape(c["h1_b"])}</span></h1>
      <p class="slh-lede">{escape(c["lede"])}</p>
    </section>
    """


def _window_html(c: dict, attrs: str) -> str:
    paths = (
        (c["p_n_wall"], "170 mm"),
        (c["p_n_window"], "2 mm Pb"),
        (c["p_e_wall"], "100 mm"),
        (c["p_e_door"], "2 mm Pb"),
        None,
        (c["p_s_wall"], "100 mm"),
        (c["p_w_wall"], "0 mm"),
    )
    rows = []
    for item in paths:
        if item is None:
            rows.append(
                f'<div class="slh-row flag"><span>{_WARN_ICON.format(s=15)}'
                f'{escape(c["p_e_duct"])}</span>{_num("r 30 mm")}</div>'
            )
        else:
            rows.append(f'<div class="slh-row"><span>{escape(item[0])}</span>{_num(item[1])}</div>')
    kv = (
        (c["source"], _num("F-18 · 555 MBq")),
        (c["patients"], _num("30")),
        (c["residence"], _num("60 min")),
        (c["engines"], escape(c["engines_v"])),
    )
    kv_html = "".join(f'<div class="slh-kv"><span>{escape(k)}</span><b>{v}</b></div>' for k, v in kv)
    return f"""
    <section class="slh slh-window" {attrs} aria-label="{escape(c["room_name"])}">
      <div class="slh-wbar"><span>{escape(c["room_name"])}<span class="slh-chip">{escape(c["check_mode"])}</span><span class="slh-chip">NCRP</span></span>
        <span style="font-size:13px;font-weight:500;color:#52606D">{escape(c["example"])}</span></div>
      <div class="slh-wbody">
        <div class="slh-col"><div class="slh-colh">{escape(c["paths"])}</div>{"".join(rows)}</div>
        <div class="slh-plan slh-dark">{_PLAN_SVG.format(label=escape(c["plan_label"]))}</div>
        <div class="slh-col"><div class="slh-colh">{escape(c["decision"])}</div>
          <div class="slh-state review"><strong>{_WARN_ICON.format(s=20)}{escape(c["review_required"])}</strong>
          <span style="font-size:14px;line-height:1.5">{escape(c["duct_reason"])}</span></div>
          {kv_html}
        </div>
      </div>
    </section>
    """


def _proof_html(c: dict, attrs: str) -> str:
    return f"""
    <section class="slh slh-proof" {attrs}>
      <div><span class="k">{escape(c["v1_label"])}</span><span class="v">{_num("1034")}<small> mm</small></span>
        <span class="n">{escape(c["v1_note"])}{_num("1033 mm")}</span></div>
      <div><span class="k">{escape(c["v2_label"])}</span><span class="v">{_num("4.53")}<small> mSv</small></span>
        <span class="n">{escape(c["v2_note"])}{_num("4.53 mSv")}</span></div>
      <div><span class="k">{escape(c["v3_label"])}</span><span class="v">{_num("11")}<small>{escape(c["v3_unit"])}</small></span>
        <span class="n">{escape(c["v3_note"])}</span></div>
    </section>
    """


def _section_head(c: dict, attrs: str, label: str, heading: str, intro: str = "") -> str:
    intro_html = f'<p class="slh-intro">{escape(c[intro])}</p>' if intro else ""
    return (
        f'<section class="slh slh-sec" {attrs}><div class="slh-label">{escape(c[label])}</div>'
        f"<h2>{escape(c[heading])}</h2>{intro_html}</section>"
    )


def _card_html(c: dict, attrs: str, kind: str) -> str:
    if kind == "barrier":
        art = (
            '<div class="slh-art slh-grid" aria-hidden="true"><i style="display:block;width:56px;height:110px;background:#102A43"></i>'
            '<i style="display:block;width:28px;height:110px;background:#0B7285"></i>'
            '<i style="display:block;width:84px;height:110px;background:#BCCCDC"></i>'
            '<svg width="110" height="110" viewBox="0 0 120 120" fill="none"><path d="M0 20 C40 30 70 80 120 104" stroke="#0B7285" stroke-width="2.5"></path><path d="M0 20 h120" stroke="#9FB3C8" stroke-dasharray="4 4"></path></svg></div>'
        )
        tone, head, body, items = "light", "barrier_h", "barrier_p", "barrier_li"
    else:
        art = (
            '<div class="slh-art slh-dark" aria-hidden="true"><svg width="220" height="140" viewBox="0 0 220 140" fill="none">'
            '<rect x="40" y="10" width="140" height="120" stroke="#9BD8DE" stroke-width="6"></rect><circle cx="110" cy="70" r="40" stroke="#0B7285"></circle>'
            '<circle cx="110" cy="70" r="22" stroke="#9BD8DE"></circle><circle cx="110" cy="70" r="7" fill="#9BD8DE"></circle>'
            '<path d="M110 70 L176 104" stroke="#F6C343" stroke-width="2" stroke-dasharray="5 4"></path><circle cx="180" cy="106" r="6" fill="#F6C343"></circle></svg></div>'
        )
        tone, head, body, items = "navy", "room_h", "room_p", "room_li"
    lis = "".join(f"<li>{escape(item)}</li>" for item in c[items])
    return (
        f'<article class="slh slh-card {tone}" {attrs}>{art}<div class="slh-cbody">'
        f"<h3>{escape(c[head])}</h3><p>{escape(c[body])}</p><ul>{lis}</ul></div></article>"
    )


def _ladder_html(c: dict, attrs: str) -> str:
    states = (
        ("pass", "#1E7B4A", "#14532D", "#FFFFFF", "solid"),
        ("review", "#B7791F", "#7A4F00", "#FFFBF0", "solid"),
        ("fail", "#B42318", "#8A1C12", "#FFFFFF", "solid"),
        ("ne", "#7B8794", "#3E4C59", "#F8FAFC", "dashed"),
    )
    cells = "".join(
        f'<div style="border-top-color:{border};border-top-style:{style};background:{bg}">'
        f'<strong style="color:{ink}">{_status_icon(kind, ink)}{escape(c["st_" + kind])}</strong>'
        f'<p>{escape(c["st_" + kind + "_p"])}</p></div>'
        for kind, border, ink, bg, style in states
    )
    return f'<section class="slh slh-ladder" {attrs}>{cells}</section>'


def _methods_html(c: dict, attrs: str) -> str:
    rows = "".join(
        f"<tr><td>{escape(m)}</td><td>{escape(model)}</td>"
        f'<td class="src"><bdi dir="ltr">{escape(src)}</bdi></td></tr>'
        for m, model, src in c["m_rows"]
    )
    return (
        f'<section class="slh slh-table" {attrs}><table><thead><tr>'
        f'<th scope="col">{escape(c["th_mod"])}</th><th scope="col">{escape(c["th_model"])}</th>'
        f'<th scope="col">{escape(c["th_src"])}</th></tr></thead><tbody>{rows}</tbody></table></section>'
    )


def _bilingual_html(c: dict, attrs: str) -> str:
    return f"""
    <section class="slh slh-bi slh-dark" {attrs}>
      <div><div class="slh-label">{escape(c["s4"])}</div><h2>{escape(c["s4_h"])}</h2>
        <p class="slh-intro">{escape(c["s4_p"])}</p></div>
      <div class="slh-pair">
        <div dir="ltr" lang="en"><small>North wall</small><strong>Control room</strong>{_num("170 mm concrete")}{_num("T = 1")}</div>
        <div dir="rtl" lang="ar"><small>الجدار الشمالي</small><strong>غرفة التحكم</strong>{_num("170 mm concrete")}{_num("T = 1")}</div>
      </div>
    </section>
    """


def _scope_html(c: dict, attrs: str) -> str:
    cards = "".join(
        f"<div><strong>{escape(title)}</strong>{escape(body)}</div>" for title, body in c["scope"]
    )
    return f'<section class="slh slh-scope" {attrs}>{cards}</section>'


def _final_html(c: dict, attrs: str) -> str:
    path = "examples/pet_uptake_representative.json"
    body = escape(c["cta_p"]).replace(escape(path), f'<code dir="ltr">{escape(path)}</code>')
    return f"""
    <section class="slh slh-final" {attrs}>
      <div><h2>{escape(c["cta_h"])}</h2><p>{body}</p></div>
      <div class="slh-stripes" aria-hidden="true"><i style="flex:3;background:#0B7285"></i><i style="flex:2;background:#3A97A6"></i><i style="flex:1.4;background:#9BD8DE"></i><i style="flex:1;background:#D4EFF2"></i></div>
    </section>
    """


def _cta_row(c: dict, key: str) -> None:
    room_col, barrier_col, draw_col, _ = st.columns([1, 1, 1.1, 1.2], gap="small")
    with room_col, st.container(key=f"slh_cta_primary_{key}"):
        st.page_link(ROOM_PAGE, label=c["cta_room"], icon=":material/architecture:")
    with barrier_col, st.container(key=f"slh_cta_barrier_{key}"):
        st.page_link(BARRIER_PAGE, label=c["cta_barrier"], icon=":material/calculate:")
    with draw_col, st.container(key=f"slh_cta_draw_{key}"):
        st.page_link(DRAW_PAGE, label=c["cta_draw"], icon=":material/draw:")


def _safe_cta_row(c: dict, key: str) -> None:
    """Page links need the multipage registry; skip them when it is absent."""
    try:
        _cta_row(c, key)
    except KeyError:
        pass


def render() -> None:
    inject_styles()
    render_sidebar("home")
    c = _COPY[i18n.current_language()]
    attrs = i18n.html_attributes()

    _html(_CSS)
    _html(_hero_html(c, attrs))
    _safe_cta_row(c, "hero")
    _html(_window_html(c, attrs))
    _html(_proof_html(c, attrs))

    _html(_section_head(c, attrs, "s1", "s1_h", "s1_p"))
    barrier_col, room_col = st.columns(2, gap="medium")
    with barrier_col:
        _html(_card_html(c, attrs, "barrier"))
        try:
            with st.container(key="slh_cta_card_barrier"):
                st.page_link(BARRIER_PAGE, label=c["cta_barrier"], icon=":material/calculate:")
        except KeyError:
            pass
    with room_col:
        _html(_card_html(c, attrs, "room"))
        try:
            with st.container(key="slh_cta_primary_card_room"):
                st.page_link(ROOM_PAGE, label=c["cta_room"], icon=":material/architecture:")
        except KeyError:
            pass

    _html(_section_head(c, attrs, "s2", "s2_h", "s2_p"))
    _html(_ladder_html(c, attrs))

    _html(_section_head(c, attrs, "s3", "s3_h"))
    _html(_methods_html(c, attrs))

    _html(_bilingual_html(c, attrs))

    _html(_section_head(c, attrs, "s5", "s5_h"))
    _html(_scope_html(c, attrs))
    _html(_final_html(c, attrs))
    _safe_cta_row(c, "final")

    render_sidebar_footer()


__all__ = ["render"]
