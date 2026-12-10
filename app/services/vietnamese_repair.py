"""Repair dictionary for the original library spreadsheet.

The spreadsheet was saved in a legacy Windows code page, so many Vietnamese letters were
replaced by '?' (e.g. "Ti?ng Vi?t"). That information is lost and cannot be decoded back
automatically, so this table maps each damaged value to its corrected text (checked by hand).
The importer applies it automatically when it detects damaged text.
"""
import unicodedata

REPAIRS = {
    "7 Bài h?c r??i v? năo b?": "7 Bài học rưỡi về não bộ",
    "?? Hoàng Ph??ng": "Đỗ Hoàng Phương",
    "??c Ph?t": "Đức Phật",
    "??nh cao ?? qu?c - ?à L?t và s? h?ng vong c?a ?ông D??ng thu?c Pháp": "Đỉnh cao đế quốc - Đà Lạt và sự hưng vong của Đông Dương thuộc Pháp",
    "?inh V? Hoàng Nguyên": "Đinh Vũ Hoàng Nguyên",
    "?o th? gi?i": "Đo thế giới",
    "B? năo và tâm trí": "Bộ não và tâm trí",
    "Buddhism, ??c Ph?t": "Buddhism, Đức Phật",
    "Cu?c ??i phía tr??c": "Cuộc đời phía trước",
    "Cu?c cách m?ng môt-c?ng-r?m": "Cuộc cách mạng một-cọng-rơm",
    "Các tri?t gia th? t?c - cu?c ??i, th?i ??i và t? t??ng c?a các nhà kinh t? v? ??i": "Các triết gia thế tục - cuộc đời, thời đại và tư tưởng của các nhà kinh tế vĩ đại",
    "Câu chuy?n ḍng sông": "Câu chuyện dòng sông",
    "Câu chuy?n ngh? thu?t (The Story of Art)": "Câu chuyện nghệ thuật (The Story of Art)",
    "Có m?t ph? v?a ?i qua ph?": "Có một phố vừa đi qua phố",
    "D??ng Th? Nh? Ư": "Dương Thị Như Ý",
    "D?n lu?n v? ??c Ph?t": "Dẫn luận về Đức Phật",
    "D?n lu?n v? Tâm lư h?c": "Dẫn luận về Tâm lý học",
    "Debt - N? - S?i Xích Vô H́nh 5000 N?m": "Debt - Nợ - Sợi Xích Vô Hình 5000 Năm",
    "Giáo d?c Mi?n Nam Vi?t Nam d??i th?i Chính quy?n Sài g̣n": "Giáo dục Miền Nam Việt Nam dưới thời Chính quyền Sài Gòn",
    "Giáo tŕnh pháp lu?t ??i c??ng": "Giáo trình pháp luật đại cương",
    "Hai M?t C?a Gia ?́nh": "Hai Mặt Của Gia Đình",
    "Hi?u v? trái tim": "Hiểu về trái tim",
    "Kh?ng ho?ng hi?n sinh": "Khủng hoảng hiện sinh",
    "Lư thuy?t t?ng l?p nhàn r?i": "Lý thuyết tầng lớp nhàn rỗi",
    "M??i ba h?c thuy?t v? b?n tính con ng??i": "Mười ba học thuyết về bản tính con người",
    "Mekong river, ??ng b?ng sông C?u Long": "Mekong river, Đồng bằng sông Cửu Long",
    "Ngh? thu?t t? duy ph?n bi?n": "Nghệ thuật tư duy phản biện",
    "Ngh? thu?t yêu: truy v?n v? b?n ch?t t́nh yêu": "Nghệ thuật yêu: truy vấn về bản chất tình yêu",
    "Nguy?n Duy C?n": "Nguyễn Duy Cần",
    "Nguy?n Kim Dung": "Nguyễn Kim Dung",
    "Nguy?n Ph??ng Anh": "Nguyễn Phương Anh",
    "Nguy?n Tr?n Cao Lâm": "Nguyễn Trần Cao Lâm",
    "Nh?ng Ngày Cu?i C?a Ḍng Mekong Hùng V?": "Những Ngày Cuối Của Dòng Mekong Hùng Vĩ",
    "Nh?ng nhà t? t??ng l?n: Nietzsche trong 60 phút": "Những nhà tư tưởng lớn: Nietzsche trong 60 phút",
    "Nhóm tác gi?": "Nhóm tác giả",
    "Ph?i trái ?úng sai": "Phải trái đúng sai",
    "Ph?m Duy Ngh?a": "Phạm Duy Nghĩa",
    "Phía nam biên gi?i, Phía tây m?t tr?i": "Phía nam biên giới, Phía tây mặt trời",
    "Quan h? nhân qu? - D?n lu?n ng?n": "Quan hệ nhân quả - Dẫn luận ngắn",
    "R?ng Na-uy": "Rừng Na-uy",
    "Rèn Luy?n T? Duy Ph?n Bi?n": "Rèn Luyện Tư Duy Phản Biện",
    "S? ??": "Số đỏ",
    "Sách Cu?c ??i C?a N?m - Entangled Life": "Cuộc Đời Của Nấm - Entangled Life",
    "T? duy nhanh và ch?m (Thinking fast and slow)": "Tư duy nhanh và chậm (Thinking Fast and Slow)",
    "Th? h? lo âu": "Thế hệ lo âu",
    "Th?m ḍ ti?m th?c": "Thăm dò tiềm thức",
    "Thích Minh Ni?m": "Thích Minh Niệm",
    "Ti?ng Vi?t": "Tiếng Việt",
    "Tr?n Tr?ng Kim": "Trần Trọng Kim",
    "Trong M?i Chúng Ta ??u Có M?t ??a Tr? C?n V? V?": "Trong Mỗi Chúng Ta Đều Có Một Đứa Trẻ Cần Vỗ Về",
    "Trung Qu?c thoát kh?i b?y nghèo nh? th? nào?": "Trung Quốc thoát khỏi bẫy nghèo như thế nào?",
    "Tṛ ch?i tâm lư": "Trò chơi tâm lý",
    "Tâm lư h?c - Think Psychology": "Tâm lý học - Think Psychology",
    "Tôi nói ǵ v? ch?y b?": "Tôi nói gì về chạy bộ",
    "Tôi t? h?c": "Tôi tự học",
    "V? Tr?ng Ph?ng": "Vũ Trọng Phụng",
    "V? án": "Vụ án",
    "Vi?t Nam s? l??c": "Việt Nam sử lược",
    "Vi?t Nam, l?ch s? t?ng quan": "Việt Nam, lịch sử tổng quan",
    "Viêt Nam, modern history": "Việt Nam, modern history",
    "b?n th? lu?n, con ng??i": "bản thể luận, con người",
    "education history, Vi?t Nam": "education history, Việt Nam",
    "hi?n sinh": "hiện sinh",
    "hài h??c": "hài hước",
    "hành tŕnh tâm linh": "hành trình tâm linh",
    "l?ch s? t? t??ng kinh t? gia": "lịch sử tư tưởng kinh tế gia",
    "lư trí, tâm lư h?c, kinh t? h?c hành vi, Nobel kinh t? h?c": "lý trí, tâm lý học, kinh tế học hành vi, Nobel kinh tế học",
    "nông nghi?p thu?n thiên nhiên": "nông nghiệp thuận thiên nhiên",
    "psychoanalysis, phân tâm h?c": "psychoanalysis, phân tâm học",
    "s? Minh Ni?m, Ph?t giáo": "sư Minh Niệm, Phật giáo",
    "social psychology, tâm lư h?c xă h?i": "social psychology, tâm lý học xã hội",
    "t?p truy?n ng?n": "tập truyện ngắn",
    "ti?t h?c, quan h? nhân qu?": "triết học, quan hệ nhân quả",
    "tri?t lư giáo d?c, h??ng d?n ng??i tr?": "triết lý giáo dục, hướng dẫn người trẻ",
    "tâm lư h?c t?ng quát": "tâm lý học tổng quát",
    "v?n h?c tr??c 1945": "văn học trước 1945"
}


def repair(value):
    if not value or ("?" not in value and not any(ord(c) > 0x1E00 for c in value)):
        return value
    return REPAIRS.get(unicodedata.normalize("NFC", value.strip()), value)
