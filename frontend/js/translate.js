// Vietnamese / English for the Bauhaus and Regular page. The page's own strings are written inline
// (mostly English, some Vietnamese), so they are translated where they reach the DOM instead of
// rewriting every module.
// shortcut: matched by wording; a new or reworded string shows untranslated until it is added here.
// Course names, sample names and the solver's diagnostics come from the data and stay as they are.

// [English, Vietnamese]
const PHRASES = [
    ["Saved plan needs review", "Cần kiểm tra lại lộ trình đã lưu"],
    ["Rebuild with current rules before saving this plan.", "Hãy tính lại theo quy định hiện tại trước khi lưu lộ trình này."],
    ["Settings", "Cài đặt"], ["Menu", "Menu"], ["By term", "Theo học kỳ"], ["By category", "Theo nhóm môn"], ["Prerequisite graph", "Đồ thị tiên quyết"],
    ["Hide not selected", "Ẩn môn chưa chọn"], ["Show reasoning", "Hiện lý do"],
    ["Hide courses the solver left out of the plan (they can still be pinned into a term)", "Ẩn các môn không nằm trong lộ trình (vẫn ghim được vào một kỳ)"],
    ["Replace the credits box with why each course is placed where it is", "Thay ô tín chỉ bằng lý do xếp môn"],
    ["Course status", "Trạng thái môn"], ["Passed", "Đạt"], ["Failed", "Rớt"], ["Scheduled", "Đã xếp"], ["Not selected", "Chưa chọn"],
    ["Unavailable", "Không mở"], ["Critical path", "Đường quan trọng"], ["Critical", "Đường quan trọng"], ["Failed · Critical", "Rớt · Đường quan trọng"],
    ["No offering in the plan, or only in terms already over", "Không có lịch mở, hoặc chỉ mở ở các kỳ đã qua"],
    ["Parameters", "Thông số"], ["Default", "Mặc định"], ["Custom", "Tùy chỉnh"], ["Balanced", "Cân bằng"], ["Light Load", "Tải nhẹ"],
    ["Toggle parameters panel", "Mở hoặc đóng bảng thông số"], ["Preset", "Mẫu"], ["TC", "TC"], ["Ideal", "Lý tưởng"],
    ["Terms", "Số kỳ"], ["Min TC", "TC tối thiểu"], ["Max TC", "TC tối đa"], ["Ideal TC", "TC lý tưởng"], ["Early (M1)", "Học sớm (M1)"],
    ["Balance (M2)", "Cân bằng (M2)"], ["Depth (w1)", "Độ sâu (w1)"], ["Rarity (w2)", "Độ hiếm (w2)"],
    ["Test Case", "Sinh viên mẫu"], ["Scenario", "Sinh viên mẫu"], ["Cohort", "Khóa"], ["Specialization", "Chuyên ngành"],
    ["Cohort & specialization", "Khóa và chuyên ngành"], ["Advanced", "Nâng cao"], ["Imported courses", "Môn đã nhập"],
    ["Confirm your cohort and specialization to import your portal courses.", "Chọn đúng khóa và chuyên ngành rồi bấm xác nhận để nhập môn từ portal."],
    ["Confirm and import", "Xác nhận và nhập môn"], ["Importing portal courses…", "Đang nhập môn từ portal…"],
    ["Invalid portal data. Run the bookmarklet again.", "Dữ liệu từ portal bị lỗi. Hãy bấm lại bookmark."],
    ["Could not load the course catalog. Try again.", "Không tải được danh sách môn. Hãy thử lại."],
    ["No portal courses matched. Check your cohort and specialization, then try again.", "Không khớp được môn nào. Kiểm tra khóa và chuyên ngành rồi thử lại."],
    ["Could not build the imported plan. Check your choices and try again.", "Không lập được lộ trình. Kiểm tra lựa chọn rồi thử lại."],
    ["Theme", "Giao diện"], ["Look & layout", "Kiểu hiển thị"],
    ["Import Studied Courses", "Menu và nhập môn đã học"], ["1. One-click Portal Bookmarklet", "1. Lấy môn đã học từ portal bằng bookmark"],
    ["Drag the button below to your bookmarks bar once. While logged into",
        "Kéo nút bên dưới lên thanh bookmark một lần. Khi đã đăng nhập"],
    [", click it to automatically fetch all semesters and open your plan here.",
        ", bấm vào đó để lấy các môn đã học ở mọi học kỳ và mở lộ trình tại đây."],
    ["HCMUS Import Courses", "HCMUS Import Courses"], ["Drag to bookmarks bar", "Kéo lên thanh bookmark"], ["Copy bookmarklet code", "Sao chép mã bookmarklet"],
    ["2. Load .json or .csv file", "2. Nạp tệp .json hoặc .csv"], ["Choose or drop a .json / .csv file", "Chọn hoặc kéo thả tệp .json / .csv"],
    ["Supports test_case JSON, course-term maps, GPABookmarklet GPA.csv, or simple course_id,term CSV",
        "Hỗ trợ JSON test_case, bảng môn - học kỳ, GPA.csv của GPABookmarklet, hoặc CSV course_id,term"],
    ["Clear imported courses", "Xóa môn đã nhập"], ["Close import dialog", "Đóng bảng"],
    ["Drag this button to your bookmarks bar, then click it while logged into new-portal3.hcmus.edu.vn.", "Hãy kéo nút này lên thanh bookmark, rồi bấm khi đã đăng nhập new-portal3.hcmus.edu.vn."],
    ["Bookmarklet code copied! Create a new bookmark and paste it as the URL.", "Đã sao chép mã. Tạo bookmark mới và dán vào ô URL."],
    ["Could not copy automatically — drag the button to your bookmarks bar instead.", "Không sao chép được. Hãy kéo nút lên thanh bookmark."],
    ["No studied courses could be matched from that file.", "Không nhận ra môn nào trong tệp này."],
    ["Cleared imported courses; reverted to selected test case.", "Đã xóa môn đã nhập, quay về sinh viên mẫu đang chọn."],
    ["Pinned", "Đã ghim"], ["Excluded", "Đã loại"], ["Clear all", "Xóa tất cả"], ["Clear all pins", "Bỏ tất cả ghim"], ["Dismiss", "Đóng thông báo"],
    ["The solver could not keep this pin", "Solver không giữ được ghim này"],
    ["Technical details", "Chi tiết kỹ thuật"], ["No plan could be built", "Không lập được lộ trình"], ["The solver reported a problem", "Solver báo có vấn đề"],
    ["The solver left it out of the plan.", "Solver không đưa môn này vào lộ trình."], ["Could not load the plan", "Không tải được lộ trình"],
    ["Could not refresh the plan (showing your last saved plan)", "Không làm mới được lộ trình (đang hiện bản lưu lần trước)"],
    ["Could not update the plan", "Không cập nhật được lộ trình"],
    ["Add course", "Thêm môn"], ["+ Add", "＋ Thêm"], ["Pick a course offered this term", "Chọn môn mở lớp trong kỳ này"], ["Close", "Đóng"],
    ["Search by course code or name...", "Tìm kiếm theo mã môn hoặc tên môn..."], ["No course can be added to this term.", "Không có môn học nào có thể thêm vào kỳ này."],
    ["No course matches your search.", "Không tìm thấy môn học phù hợp với từ khóa."], ["Pin to term:", "Ghim vào kỳ:"],
    ["No valid offering term satisfies the prerequisites for this course.", "Không tìm thấy kỳ mở lớp hợp lệ thỏa điều kiện tiên quyết cho môn này."],
    ["← Back to categories", "← Về danh sách môn"], ["Graph dimension", "Kiểu đồ thị"], ["Zoom in", "Phóng to"], ["Zoom out", "Thu nhỏ"], ["Fit all", "Xem toàn bộ"],
    ["Course actions", "Thao tác với môn"], ["Pin", "Ghim"], ["Unpin", "Bỏ ghim"], ["Exclude", "Loại"], ["Allow", "Cho phép lại"],
    ["The prerequisite graph needs a browser with WebGL 2 support.", "Đồ thị tiên quyết cần trình duyệt hỗ trợ WebGL 2."],
    ["Reading prerequisites and offered terms", "Đọc môn tiên quyết và lịch mở lớp"], ["Balancing credit load across terms", "Cân bằng tín chỉ giữa các kỳ"],
    ["Verifying the plan", "Kiểm tra lộ trình"], ["Working through every term the courses can be offered in.", "Đang duyệt mọi học kỳ có thể mở môn."],
    ["Tip: hover a pin or exclude button and the next plan is often ready before you click.", "Mẹo: rê chuột lên nút ghim hoặc loại, lộ trình tiếp theo thường sẵn trước khi bạn bấm."],
    ["Done", "Xong"], ["Solver confirmed the draft", "Solver xác nhận bản nháp"], ["Click to dismiss", "Bấm để đóng"],
    ["Menu · Import & Export", "Menu · Nhập và lưu"],
    ["2. Open Courses or Saved Plan (.json / .csv)", "2. Mở tệp môn đã học hoặc lộ trình đã lưu (.json / .csv)"],
    ["Supports exported plan JSON, test_case JSON, GPABookmarklet GPA.csv, or simple course_id,term CSV",
        "Hỗ trợ lộ trình đã lưu, JSON test_case, GPA.csv của GPABookmarklet, hoặc CSV course_id,term"],
    ["3. Save or print your plan", "3. Lưu hoặc in lộ trình"],
    ["Save: a file with your whole plan, including pins and removed courses.", "Lưu: tệp chứa toàn bộ lộ trình, gồm cả môn đã ghim và đã loại."],
    ["Print: a clean table by term (Ctrl+P works too).", "In: bảng gọn theo học kỳ (bấm Ctrl+P cũng được)."],
    ["Save plan (.json)", "Lưu lộ trình (.json)"], ["Print / Save as PDF", "In / lưu PDF"],
    ["There is no plan to save yet.", "Chưa có lộ trình để lưu."],
    ["Loading plan", "Đang mở lộ trình"], ["Restored saved plan (100% match)", "Đã mở lại lộ trình đã lưu (khớp 100%)"],
    ["Saved roadmap restored (curriculum offerings changed)", "Đã mở lộ trình đã lưu (lịch mở môn đã thay đổi)"],
    ["Showing exact saved placements, though some slots no longer match current offerings.", "Đang giữ đúng vị trí đã lưu, dù một số môn không còn khớp lịch mở hiện tại."],
    ["Re-solve with current rules", "Tính lại theo quy định hiện tại"], ["Keep viewing saved plan", "Giữ lộ trình đã lưu"],
    ["Could not load imported plan", "Không mở được lộ trình"], ["Not selected in the saved plan.", "Lộ trình đã lưu không chọn môn này."],
    ["Prerequisite(s)", "Môn tiên quyết"], ["Unavailable: the course plan has no offering for it, so the solver cannot place it.", "Không mở: kế hoạch đào tạo không có lịch mở môn này nên không xếp được."],
    ["Unavailable: it is only offered in terms that are already over.", "Không mở: môn này chỉ mở ở các kỳ đã qua."],
    ["No prerequisites, so it can be placed in any term it is offered.", "Không có môn tiên quyết, xếp được vào bất kỳ kỳ nào có mở."],
    ["Political theory · required", "Lý luận chính trị · bắt buộc"],
    ["Social sciences, economics, skills · elective", "Khoa học xã hội, kinh tế, kỹ năng · tự chọn"],
    ["Math, computing, natural sciences · required", "Toán, tin học, khoa học tự nhiên · bắt buộc"],
    ["Mathematics · elective", "Toán · tự chọn"],
    ["Natural sciences, environment · elective", "Khoa học tự nhiên, môi trường · tự chọn"],
    ["Core major courses · required", "Cơ sở ngành · bắt buộc"],
    ["Specialization · required", "Chuyên ngành · bắt buộc"],
    ["Specialization · elective", "Chuyên ngành · tự chọn"],
    ["Free specialization · elective", "Chuyên ngành tự do · tự chọn"],
    ["Graduation · elective", "Tốt nghiệp · tự chọn"],
];

// [pattern, replacement], by target language. $1... are the pattern's groups.
const PATTERNS = {
    vi: [
        [/^(\d+) courses$/i, "$1 môn"], [/^(\d+) Failed$/i, "$1 môn rớt"], [/^Imported \((\d+) passed\)$/i, "Môn đã nhập ($1 môn đạt)"],
        [/^Max (\d+) TC$/i, "Tối đa $1 TC"], [/^Fast-track$/i, "Học vượt"], [/^TERM (\d+)$/, "HỌC KỲ $1"], [/^Term (\d+)$/, "Học kỳ $1"], [/^term (\d+)$/, "kỳ $1"],
        [/^Pin (\S+) to term (\d+)$/, "Ghim $1 vào kỳ $2"], [/^Pin (\S+)$/, "Ghim $1"], [/^Unpin (\S+)$/, "Bỏ ghim $1"],
        [/^Apply (.+) preset$/, "Áp dụng mẫu $1"],
        [/^Failed in term (\d+) · Retake in term (\d+)\.$/, "Rớt ở kỳ $1 · Học lại ở kỳ $2."], [/^Failed in term (\d+)\.$/, "Rớt ở kỳ $1."],
        [/^Already passed \(term (\d+)\), nothing to schedule\.$/, "Đã đạt (kỳ $1), không cần xếp."],
        [/^Failed earlier \(term (\d+)\), must be retaken to earn graduation credits\.$/, "Đã rớt (kỳ $1), cần học lại mới được tính tín chỉ môn này."],
        [/^Prerequisite\(s\) (.+) were already attempted, so this course is unlocked\.$/, "Môn tiên quyết $1 đã được học qua nên môn này được mở."],
        [/^Not selected: the solver met the graduation requirements without it\. Offered in term\(s\) (.+); pin it to a term to force it in\.$/, "Chưa chọn: lộ trình đủ điều kiện tốt nghiệp mà không cần môn này. Mở ở kỳ $1, ghim nếu muốn học."],
        [/^Its prerequisites are not scheduled: (.+)\.$/, "Môn tiên quyết chưa được xếp: $1."],
        [/^Prerequisite (\S+) is in term (\d+), so this must come after it\.$/, "Môn tiên quyết $1 ở kỳ $2 nên môn này phải học sau."],
        [/^Prerequisite (\S+) has no scheduled term\.$/, "Môn tiên quyết $1 chưa có kỳ học."],
        [/^Term (\d+) is the earliest its prerequisite chain allows\.$/, "Kỳ $1 là sớm nhất theo chuỗi môn tiên quyết."],
        [/^Earliest possible is term (\d+); placed (\d+) term\(s\) later to keep each term within (\d+)-(\d+) credits \(term (\d+) has (\d+)\)\.$/, "Sớm nhất là kỳ $1, xếp lùi $2 kỳ để mỗi kỳ trong $3-$4 tín chỉ (kỳ $5 có $6)."],
        [/^Offered in semester slot (\d+) of the year, which matches term (\d+)\.$/, "Mở vào học kỳ $1 trong năm, khớp với kỳ $2."],
        [/^Unlocks (\d+) other course\(s\), so it is scheduled before them\.$/, "Mở khóa $1 môn khác nên được xếp trước."],
        [/^The plan does not keep (.+) as pinned$/, "Lộ trình không giữ được ghim $1"],
        [/^Couldn't apply (.+): the solver could not keep it$/, "Không áp dụng được $1: solver không giữ được"],
        [/^Solver adjusted (\d+) courses?$/, "Solver đã chỉnh $1 môn"],
        [/^(Solving|Re-solving): (.+)…$/, (m, a, b) => `${a === "Solving" ? "Đang tính" : "Đang tính lại"}: ${translate(b, "vi")}…`],
        [/^(\d+)s, still going$/, "$1 giây, vẫn đang chạy"],
        [/^(\d+) courses sit on the critical path: a slip in any of them delays the finish\.$/, "$1 môn nằm trên đường quan trọng: trễ một môn là trễ tốt nghiệp."],
        [/^(\S+) unlocks (\d+) later courses, so it is worth taking early\.$/, "$1 mở khóa $2 môn sau, nên học sớm."],
        [/^(\d+) courses over (\d+) terms is about (\d+) credits a term\.$/, "$1 môn trong $2 kỳ, khoảng $3 tín chỉ mỗi kỳ."],
        [/^(\d+) courses have room to move without delaying graduation\.$/, "$1 môn có thể dời mà không trễ tốt nghiệp."],
        [/^Loaded (\d+) passed courses from (.+?)(?: \((\d+) failed — retake enabled\))?\.$/, (m, n, f, k) => `Đã nạp ${n} môn đạt từ ${f}${k ? ` (${k} môn rớt, cần học lại)` : ""}.`],
        [/^Imported (\d+) passed courses from portal(?: \((\d+) failed — retake enabled\))?\.$/, (m, n, k) => `Đã lấy ${n} môn đạt từ portal${k ? ` (${k} môn rớt, cần học lại)` : ""}.`],
        [/^Could not parse file: (.+)$/, "Không đọc được tệp: $1"],
        [/^Saved (\S+)\. Load it in box 2 to get this plan back\.$/, "Đã lưu $1. Mở tệp này ở mục 2 để xem lại đúng lộ trình."],
        [/^Restored planned roadmap from (.+)\.$/, "Đã mở lộ trình từ $1."],
        [/^Restored exact saved plan \((\d+) courses? kept over fresh solve\)$/, "Đã mở đúng lộ trình đã lưu ($1 môn khác với kết quả tính mới)"],
        [/^Placed at term (\d+) from saved plan\.$/, "Xếp ở kỳ $1 theo lộ trình đã lưu."],
        [/^Removed from curriculum: (.+)$/, "Không còn trong chương trình: $1"],
        [/^No longer offered in saved term: (.+)$/, "Không còn mở ở kỳ đã lưu: $1"],
    ],
    en: [
        [/^(\d+) môn hợp lệ thỏa môn tiên quyết và lịch mở lớp$/, "$1 courses meet the prerequisites and are offered"],
        [/^Kỳ (\d+) \(hiện tại\)$/, "Term $1 (current)"], [/^Kỳ (\d+)$/, "Term $1"], [/^Toàn khóa$/, "All terms"],
        [/^Bỏ cấm (\S+)$/, "Allow $1 again"], [/^Bỏ (\S+) ở kỳ (\d+)$/, "Remove $1 from term $2"], [/^Bỏ (\S+) khỏi CTĐT$/, "Remove $1 from the curriculum"],
    ],
};

const lookup = {
    vi: new Map(PHRASES.map(([en, vi]) => [en, vi])),
    en: new Map(PHRASES.map(([en, vi]) => [vi, en])),
};

/** One string into `lang`; text that is unknown (or already in that language) comes back unchanged. */
export function translate(text, lang) {
    const core = String(text).trim();
    if (!core) return text;
    const wrap = (out) => String(text).replace(core, () => out);
    if (lookup[lang].has(core)) return wrap(lookup[lang].get(core));
    for (const [re, to] of PATTERNS[lang]) if (re.test(core)) return wrap(core.replace(re, to));
    // composed lines: reasons are joined with newlines, summaries and chips with " · " or " | "
    for (const sep of ["\n", " | ", " · "]) {
        if (core.includes(sep)) return wrap(core.split(sep).map((part) => translate(part, lang)).join(sep));
    }
    return text;
}

const ATTRS = ["title", "aria-label", "placeholder"];
const seen = new WeakMap(); // node -> { key: { source, shown } }, so switching language starts from the page's own text

function apply(node, key, read, write, lang) {
    const now = read();
    if (now == null) return;
    let record = seen.get(node);
    if (!record) seen.set(node, (record = {}));
    const entry = record[key] && record[key].shown === now ? record[key] : {source: now};
    entry.shown = translate(entry.source, lang);
    record[key] = entry;
    if (entry.shown !== now) write(entry.shown);
}

function visit(root, lang) {
    if (root.nodeType === Node.TEXT_NODE) {
        if (!root.parentElement?.closest("script, style, pre, [data-no-translate], .item-name, .course-card:not(.add-course-card) h3")) {
            apply(root, "text", () => root.data, (v) => {
                root.data = v;
            }, lang);
        }
        return;
    }
    if (root.nodeType !== Node.ELEMENT_NODE || root.matches("script, style, [data-no-translate]")) return;
    for (const attr of ATTRS) {
        if (root.hasAttribute(attr)) apply(root, attr, () => root.getAttribute(attr), (v) => root.setAttribute(attr, v), lang);
    }
    for (const child of root.childNodes) visit(child, lang);
}

let current = "vi";
let observer;

/** Translate the page now and keep translating whatever the app renders later. */
export function setPageLanguage(lang) {
    current = lang;
    document.documentElement.lang = lang;
    visit(document.body, current);
    if (observer) return;
    observer = new MutationObserver((changes) => {
        for (const change of changes) {
            if (change.type === "childList") change.addedNodes.forEach((n) => visit(n, current));
            else if (change.type === "characterData") visit(change.target, current);
            else apply(change.target, change.attributeName, () => change.target.getAttribute(change.attributeName), (v) => change.target.setAttribute(change.attributeName, v), current);
        }
    });
    observer.observe(document.body, {
        subtree: true,
        childList: true,
        characterData: true,
        attributes: true,
        attributeFilter: ATTRS
    });
    const nativeAlert = window.alert.bind(window);
    window.alert = (message) => nativeAlert(translate(message, current));
}
