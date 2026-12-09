import {buildScheduleTerms} from "./plan_export.js";
import {el} from "./dom.js";
import {t} from "../simple/i18n.js";

const NOTES = {passed: "print_passed", retake: "retake", failed: "failed_mark"};

function content(data) {
    if (!data) return [el("h1", {text: t("print_wait")})];
    const row = (cells, tag = "td") => el("tr", {}, cells.map((text) => el(tag, {text: String(text)})));
    const terms = buildScheduleTerms(data);
    const major = data?.limits?.major;
    return [
        el("h1", {text: major ? `${t("title")} - ${t("m_" + major)}` : t("title")}),
        ...(data.stale ? [el("p", {text: t("print_stale")})] : []),
        ...terms.map((term) =>
            el("section", {}, [
                el("h2", {text: `${t("term", {t: term.hoc_ky})} - ${t("credits", {n: term.tong_tin_chi})}`}),
                el("table", {}, [
                    row([t("col_code"), t("col_name"), t("col_credits"), t("col_note")], "th"),
                    ...term.danh_sach_mon.map((m) =>
                        row([m.ma_mon, m.ten_mon, m.tin_chi, NOTES[m.trang_thai] ? t(NOTES[m.trang_thai]) : ""])),
                ]),
            ])),
    ];
}

export function initPrintView(getData) {
    const box = el("div", {class: "print-plan", attrs: {"data-no-translate": ""}});
    document.body.append(box);
    window.addEventListener("beforeprint", () => box.replaceChildren(...content(getData())));
}
