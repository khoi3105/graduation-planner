const DICT = {
  vi: {
    restore_failed: "Dữ liệu đã lưu không còn cho ra lộ trình hợp lệ nên đã được xóa. Đang hiển thị lộ trình mặc định.", toast_failed: "Lập lộ trình thất bại", toast_not_applied: "Chưa áp dụng được thay đổi", toast_built: "Lập lộ trình thành công", toast_updated: "Đã cập nhật lộ trình",
    case_imported: "Điểm đã nhập của tôi", retake: "học lại", retakes: "{n} môn rớt được xếp học lại.", not_retaken: "{n} môn rớt không xếp học lại.", replaced_block: "Môn rớt không xếp học lại ({n})", failed_mark: "đã rớt",
    r_failed_skipped: "Đã rớt ở học kỳ {term}. Lộ trình đủ điều kiện mà không cần học lại môn này. Ghim vào một kỳ nếu muốn học.",
    loading: "Đang tính lộ trình...", loading_time: "Đã chạy {s} giây", loading_slow: "Trường hợp này khó nên cần thêm thời gian, trang không bị treo ({s} giây).",
    bm_title: "Lấy điểm từ portal", bm_step1: "Kéo nút bên dưới lên thanh dấu trang (bookmark) của trình duyệt, chỉ cần làm một lần.",
    bm_step2: "Đăng nhập new-portal3.hcmus.edu.vn.", bm_step3: "Bấm dấu trang vừa tạo. Điểm sẽ được lấy và lộ trình mở ra ở tab mới.",
    bm_copy: "Sao chép mã", bm_drag: "Hãy kéo nút này lên thanh dấu trang, đừng bấm ở đây.",
    bm_copied: "Đã sao chép. Tạo một dấu trang mới rồi dán vào ô địa chỉ (URL).", bm_copy_failed: "Không sao chép được. Hãy kéo nút lên thanh dấu trang.",
    file_title: "Hoặc chọn tệp điểm", file_help: "Tệp .json hoặc .csv.", file_choose: "Chọn tệp", import_clear: "Xóa điểm đã nhập",
    r_retake_failed: "Đã rớt ở học kỳ {term}, phải học lại.", r_prereq_unlocked_by_attempt: "Môn tiên quyết {courses} đã được học qua nên môn này được mở.",
    title: "Lộ trình học tập", theme: "Giao diện", student: "Sinh viên", major: "Chuyên ngành",
    import: "Nhập điểm", build: "Lập lộ trình", more: "Tùy chọn khác",
    min_cr: "Tín chỉ tối thiểu / kỳ", max_cr: "Tín chỉ tối đa / kỳ", terms_n: "Số kỳ", default: "mặc định",
    tab_terms: "Theo học kỳ", tab_groups: "Theo nhóm môn", removed: "Môn đã gỡ ({n})", undo: "Hoàn tác",
    add_title: "Thêm môn vào học kỳ {t}", search: "Tìm theo mã hoặc tên môn", all_groups: "Tất cả nhóm",
    close: "Đóng", add_btn: "+ Thêm môn", add: "Thêm", no_match: "Không có môn phù hợp.",
    add_count: "{n} môn có thể thêm. Học kỳ {t} đang có {u}/{m} tín chỉ.", now_in: "Đang ở học kỳ {t}",
    summary: "Còn {c} tín chỉ, {n} học kỳ (từ học kỳ {a} đến học kỳ {b}). Đã học {p} tín chỉ.", summary_done: "Đã học {p} tín chỉ.",
    done_block: "Đã hoàn thành ({n} môn)", credits: "{n} tín chỉ", cr: "{n} TC", term: "Học kỳ {t}",
    in_plan: "{a}/{b} môn trong lộ trình", why: "Vì sao môn này ở đây?",
    pinned_tip: "Đang ghim ở học kỳ {t}. Bấm để bỏ ghim", pin_tip: "Ghim môn vào một học kỳ", remove_tip: "Gỡ môn khỏi lộ trình",
    pick_term: "Chọn học kỳ...", pick_label: "Chọn học kỳ để ghim", passed_in: "Đã học (kỳ {t})", gone: "Đã gỡ",
    no_offer: "Chưa có lịch mở", pinned_in: "Học kỳ {t} (đã ghim)", you_pinned: "Bạn đã ghim môn này vào học kỳ {t}.",
    cycle: "Dữ liệu chương trình có vòng lặp môn tiên quyết, kết quả có thể chưa chính xác.",
    not_applied: "Chưa áp dụng thay đổi này, lộ trình cũ được giữ nguyên.", cant_build: "Không lập được lộ trình: {e}",
    http_err: "Lỗi {n}", no_match_file: "Không nhận ra môn nào trong tệp này.", imported: "Đã nhập từ {f}: {n} môn đạt, {k} môn rớt.",
    read_err: "Không đọc được tệp: {e}",
    r_already_passed: "Đã học xong ở học kỳ {term}.", r_no_offering: "Chưa có lịch mở môn này nên không xếp được.",
    r_no_remaining_offering: "Môn này chỉ mở ở các kỳ đã qua.",
    r_not_selected: "Chưa cần học môn này để đủ điều kiện tốt nghiệp. Ghim vào một kỳ nếu muốn học.",
    r_prereqs_unscheduled: "Các môn tiên quyết chưa được xếp: {courses}.", r_no_prereqs: "Không có môn tiên quyết.",
    r_after_prereq: "Phải học sau {course} (học kỳ {term}).", r_prereq_unscheduled: "Môn tiên quyết {course} chưa có kỳ học.",
    r_earliest_possible: "Học kỳ {term} là sớm nhất có thể theo chuỗi môn tiên quyết.",
    r_delayed: "Sớm nhất có thể là học kỳ {earliest}, nhưng xếp lùi {terms_later} kỳ để mỗi kỳ giữ trong {min_credits} đến {max_credits} tín chỉ.",
    r_offered_slot: "Trường mở môn này vào học kỳ {term}.", r_unlocks: "Mở khóa {count} môn khác nên được xếp trước.",
    g_DC_LLCT_BB: "Lý luận chính trị · bắt buộc", g_DC_KHXH_TC: "Khoa học xã hội, kinh tế, kỹ năng · tự chọn",
    g_DC_TOANTIN_BB: "Toán, tin học, khoa học tự nhiên · bắt buộc", g_DC_TC_TOAN: "Toán · tự chọn",
    g_DC_TC_KHTN: "Khoa học tự nhiên, môi trường · tự chọn", g_CSN_BB: "Cơ sở ngành · bắt buộc",
    g_CN_BB: "Chuyên ngành · bắt buộc", g_CN_TC: "Chuyên ngành · tự chọn", g_CN_TD: "Chuyên ngành tự do · tự chọn",
    g_TN_TC: "Tốt nghiệp · tự chọn",
    m_cntt: "Công nghệ thông tin", m_ktpm: "Kỹ thuật phần mềm", m_khmt: "Khoa học máy tính", m_attt: "An toàn thông tin",
    m_httt: "Hệ thống thông tin", m_khdl: "Khoa học dữ liệu", m_cngt: "Công nghệ tri thức",
    m_mmt: "Mạng máy tính và viễn thông", m_tgmt: "Thị giác máy tính",
  },
  en: {
    restore_failed: "The saved data no longer produces a valid plan, so it was cleared. Showing the default plan.", toast_failed: "Could not build the plan", toast_not_applied: "Change not applied", toast_built: "Plan built successfully", toast_updated: "Plan updated",
    case_imported: "My imported grades", retake: "retake", retakes: "{n} failed course(s) scheduled for a retake.", not_retaken: "{n} failed course(s) not repeated.", replaced_block: "Failed courses not repeated ({n})", failed_mark: "failed",
    r_failed_skipped: "Failed in term {term}. The plan meets the requirements without repeating it. Pin it to a term if you want to take it.",
    loading: "Building your plan...", loading_time: "{s}s elapsed", loading_slow: "This is a hard case and needs more time. The page is not frozen ({s}s).",
    bm_title: "Import from the portal", bm_step1: "Drag the button below to your bookmarks bar. You only need to do this once.",
    bm_step2: "Sign in to new-portal3.hcmus.edu.vn.", bm_step3: "Click that bookmark. Your scores are collected and the plan opens in a new tab.",
    bm_copy: "Copy code", bm_drag: "Drag this button to your bookmarks bar instead of clicking it here.",
    bm_copied: "Copied. Create a new bookmark and paste it as the URL.", bm_copy_failed: "Could not copy. Drag the button to your bookmarks bar.",
    file_title: "Or load a grades file", file_help: "A .json or .csv file.", file_choose: "Choose file", import_clear: "Clear imported grades",
    r_retake_failed: "Failed in term {term}, so it must be retaken.", r_prereq_unlocked_by_attempt: "Prerequisite {courses} was already attempted, so this course is unlocked.",
    title: "Study plan", theme: "Theme", student: "Student", major: "Major",
    import: "Import grades", build: "Build plan", more: "More options",
    min_cr: "Min credits / term", max_cr: "Max credits / term", terms_n: "Number of terms", default: "default",
    tab_terms: "By term", tab_groups: "By course group", removed: "Removed courses ({n})", undo: "Undo",
    add_title: "Add a course to term {t}", search: "Search by code or name", all_groups: "All groups",
    close: "Close", add_btn: "+ Add course", add: "Add", no_match: "No matching courses.",
    add_count: "{n} courses can be added. Term {t} has {u}/{m} credits.", now_in: "Currently in term {t}",
    summary: "{c} credits left, {n} terms (term {a} to term {b}). {p} credits completed.", summary_done: "{p} credits completed.",
    done_block: "Completed ({n} courses)", credits: "{n} credits", cr: "{n} cr", term: "Term {t}",
    in_plan: "{a}/{b} courses in plan", why: "Why is this course here?",
    pinned_tip: "Pinned to term {t}. Click to unpin", pin_tip: "Pin course to a term", remove_tip: "Remove course from plan",
    pick_term: "Choose a term...", pick_label: "Choose a term to pin", passed_in: "Completed (term {t})", gone: "Removed",
    no_offer: "Not offered", pinned_in: "Term {t} (pinned)", you_pinned: "You pinned this course to term {t}.",
    cycle: "The curriculum data has a prerequisite cycle, so the result may be inaccurate.",
    not_applied: "That change was not applied. The previous plan is kept.", cant_build: "Could not build the plan: {e}",
    http_err: "Error {n}", no_match_file: "No courses in this file could be matched.", imported: "Imported from {f}: {n} passed, {k} failed.",
    read_err: "Could not read the file: {e}",
    r_already_passed: "Already completed in term {term}.", r_no_offering: "This course has no scheduled offering, so it cannot be placed.",
    r_no_remaining_offering: "This course is only offered in terms that are already over.",
    r_not_selected: "Not needed to meet the graduation requirements. Pin it to a term if you want to take it.",
    r_prereqs_unscheduled: "Its prerequisites are not scheduled: {courses}.", r_no_prereqs: "No prerequisites.",
    r_after_prereq: "Must come after {course} (term {term}).", r_prereq_unscheduled: "Prerequisite {course} has no term yet.",
    r_earliest_possible: "Term {term} is the earliest its prerequisite chain allows.",
    r_delayed: "Earliest possible is term {earliest}, but it is placed {terms_later} term(s) later to keep each term within {min_credits} to {max_credits} credits.",
    r_offered_slot: "The school offers this course in term {term}.", r_unlocks: "Unlocks {count} other course(s), so it is placed earlier.",
    g_DC_LLCT_BB: "Political theory · required", g_DC_KHXH_TC: "Social sciences, economics, skills · elective",
    g_DC_TOANTIN_BB: "Math, computing, natural sciences · required", g_DC_TC_TOAN: "Mathematics · elective",
    g_DC_TC_KHTN: "Natural sciences, environment · elective", g_CSN_BB: "Core major courses · required",
    g_CN_BB: "Specialization · required", g_CN_TC: "Specialization · elective", g_CN_TD: "Free specialization · elective",
    g_TN_TC: "Graduation · elective",
    m_cntt: "Information Technology", m_ktpm: "Software Engineering", m_khmt: "Computer Science", m_attt: "Information Security",
    m_httt: "Information Systems", m_khdl: "Data Science", m_cngt: "Knowledge Engineering",
    m_mmt: "Computer Networks and Telecommunications", m_tgmt: "Computer Vision",
  },
};

let lang = "vi";
try { lang = localStorage.getItem("lang") || (navigator.language?.startsWith("en") ? "en" : "vi"); } catch { /* storage blocked */ }

export const getLang = () => lang;
export function setLang(l) {
  lang = l;
  try { localStorage.setItem("lang", l); } catch { /* storage blocked */ }
  document.documentElement.lang = l;
}
export function t(key, vars = {}) {
  const text = DICT[lang][key] ?? DICT.vi[key] ?? key;
  return text.replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? "");
}
/** Fill every [data-i18n] (text), [data-i18n-ph] (placeholder) and [data-i18n-title] element. */
export function translatePage() {
  document.title = t("title");
  for (const n of document.querySelectorAll("[data-i18n]")) n.textContent = t(n.dataset.i18n);
  for (const n of document.querySelectorAll("[data-i18n-ph]")) n.placeholder = t(n.dataset.i18nPh);
  for (const n of document.querySelectorAll("[data-i18n-title]")) n.title = t(n.dataset.i18nTitle);
}
