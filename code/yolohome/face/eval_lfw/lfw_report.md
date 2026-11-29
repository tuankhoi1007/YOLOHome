# Đánh giá YuNet + SFace trên LFW

Ngày chạy: 2026-11-29 04:16 UTC.

Bài này đo pipeline nhận diện **đang dùng để mở cửa**, trên giao thức xác minh LFW View 2. Benchmark không ghi `threshold.json`, không sửa `.env`, không dùng ảnh này làm mẫu đăng ký. Ngưỡng mặc định trong code lúc chạy là 0,434.

## Phương pháp

- Phát hiện: YuNet `face_detection_yunet_2023mar.onnx`, `cv2.FaceDetectorYN` với ngưỡng điểm 0.900, NMS 0.300, top 5000. Đúng tham số trong `FaceEngine`.
- Ảnh đưa vào detector là ảnh gốc, không resize, không cắt sẵn. Kích thước gặp trong protocol: 250x250 (7701).
- Một ảnh chỉ có vector khi YuNet trả **đúng một** mặt, rồi `alignCrop` và `FaceRecognizerSF.feature`. Đây là nhánh tính điểm trong `unlock.py` (khung 0 mặt hoặc từ 2 mặt bị bỏ). `embed_image` cũng trả `None` trong các ca đó. Ảnh 112×112 mới đi tắt, coi như đã căn; LFW không dùng đường tắt.
- Lúc **đăng ký**, cửa còn loại mặt nhỏ hơn 80 px hoặc ảnh mờ (Laplacian < 40). Lúc **quét mở cửa** không có hai chặn đó. Benchmark theo lúc quét.
- Vector 128 chiều chuẩn hóa L2 bằng `engine.unit`. Điểm cặp là tích vô hướng của hai vector đã chuẩn hóa, cùng phép `Gallery.scores` (cosine, 1 là trùng hướng). Không có mẫu trung bình: LFW là ảnh với ảnh, đúng kiểu ngưỡng 0,363 của OpenCV được ghi trong `engine.py`.
- Chênh lớn nhất giữa tích vô hướng trước và sau lần `unit` thứ hai trên các cặp đo được: 0,00000018. `FaceRecognizerSF.match` (cosine) lệch 0,00000000 trên một cặp kiểm tra.
- Mô hình: `face_detection_yunet_2023mar.onnx` (SHA-256 `8f2383e4dd3cfbb4…`), `face_recognition_sface_2021dec.onnx` (SHA-256 `0ba9fbfa01b5270c…`).

## Môi trường

| | |
| --- | --- |
| Python | 3.12.3 |
| OpenCV | 4.11.0 |
| NumPy | 2.5.5 |
| Matplotlib | 3.11.2 |
| Máy | Linux-6.12.113+-x86_64-with-glibc2.39, 4 CPU |
| Thời gian trích vector | 8,2 ms/ảnh trên 7701 ảnh. Số này đo lúc trích vector; lần ghi báo cáo dùng cache. |

## Dữ liệu

Dùng **LFW gốc, chưa funnel** (`lfw.tgz`, không phải `lfw-funneled` và không phải ảnh đã cắt 112). Funnel là một bước căn thêm mà cửa không làm. Ảnh đầy đủ để YuNet tự tìm mặt, rồi SFace tự `alignCrop`.

| | |
| --- | --- |
| Archive | `lfw.tgz`, SHA-256 `055f7d9c632d7370e6fb4afc7468d40f970c34a80d4c6f50ffec63f5a8d536c0` |
| Protocol | `pairs.txt`, SHA-256 `ea42330c62c92989f9d7c03237ed5d591365e89b3e649747777b70e692dc1592` |
| Nguồn | figshare (bản scikit-learn dùng), dự phòng `vis-www.cs.umass.edu` |
| Ảnh trong archive | 13233 |
| Protocol | 6000 cặp, 3000 cùng người, 3000 khác người, 10 fold × 600 cặp |
| Ảnh khác nhau mà protocol đụng tới | 7701 |

Số ảnh trong `pairs.txt` là số trên tên file (`Name/Name_0001.jpg`), không phải chỉ số 0.

## Lỗi phát hiện

Luật, đúng code cửa: không có đúng một mặt thì ảnh đó không có vector.

Hai cách cộng vào chỉ số, cả hai đều tính từ cùng một lần chạy:

1. **Tính là không khớp** (bảng protocol, đủ 6000 cặp). Cặp thiếu vector nhận điểm -2.0 (ngoài đoạn cosine [-1, 1]). Mọi ngưỡng báo cáo đều lớn hơn điểm này nên cặp bị dự đoán là khác người. Cặp cùng người bị tính là từ chối nhầm. Cặp khác người bị tính là từ chối đúng, không làm tăng FAR.
2. **Bỏ khỏi mẫu** (bảng chỉ cặp có mặt). Đo chất lượng vector khi YuNet đã thấy đúng một mặt. Mẫu số không còn là 6000.

| Trạng thái ảnh | Số ảnh trong protocol |
| --- | ---: |
| Đúng một mặt | 7120 |
| Không thấy mặt | 70 |
| Từ hai mặt | 511 |

| Cặp | Số |
| --- | ---: |
| Đủ mặt cả hai ảnh | 5161 |
| Lỗi phát hiện | 839 |
| Trong đó cùng người | 441 |
| Trong đó khác người | 398 |

Tổ hợp trạng thái hai ảnh trên các cặp lỗi:

| Ảnh 1 + ảnh 2 | Số cặp |
| --- | ---: |
| từ hai mặt + đủ mặt | 345 |
| đủ mặt + từ hai mặt | 333 |
| không thấy mặt + đủ mặt | 57 |
| đủ mặt + không thấy mặt | 49 |
| từ hai mặt + từ hai mặt | 46 |
| từ hai mặt + không thấy mặt | 6 |
| không thấy mặt + từ hai mặt | 3 |

Phần lớn ảnh lỗi là từ hai mặt trở lên (511 ảnh). YuNet không thấy mặt chỉ 70 ảnh. Cửa bỏ cả hai, nên cặp dính một ảnh như vậy không có điểm cosine.

## Chỉ số

Accuracy 10 fold: với mỗi fold, ngưỡng là ngưỡng **cao nhất** đạt accuracy tối đa trên 9 fold còn lại (dự đoán khớp khi cosine ≥ ngưỡng; hòa accuracy thì giữ ngưỡng cao hơn). Accuracy báo cáo là accuracy trên fold bị giấu. Trung bình ± độ lệch chuẩn **mẫu** (chia n−1) của 10 fold. Sai số chuẩn của trung bình = độ lệch chuẩn đó / √10.

TAR tại FAR ≤ 1% và ≤ 0,1% là TAR lớn nhất của một ngưỡng thật trên chính tập đó sao cho FAR không vượt mức (không nội suy). EER là giao điểm nội suy FAR = FRR trên ROC. AUC là diện tích hình thang dưới ROC; đã đối chiếu thống kê Mann–Whitney, lệch dưới 1e-6.

| Chỉ số | Đủ 6000 cặp, lỗi = không khớp | Chỉ cặp có đúng một mặt |
| --- | ---: | ---: |
| Số cặp (cùng / khác người) | 6000 (3000 / 3000) | 5161 (2559 / 2602) |
| Accuracy 10 fold | 91,80% ± 1,14% | 99,01% ± 0,57% |
| Sai số chuẩn của trung bình | 0,36% | 0,18% |
| ROC AUC | 0,8591 | 0,9950 |
| EER | 15,367% | 1,250% |
| TAR tại FAR ≤ 1% | 84,23% (ngưỡng 0,2927, FAR thực 1,000%) | 98,71% (ngưỡng 0,2985, FAR thực 0,999%) |
| TAR tại FAR ≤ 0,1% | 83,87% (ngưỡng 0,3443, FAR thực 0,100%) | 98,01% (ngưỡng 0,3648, FAR thực 0,077%) |
| Accuracy tại 0,363 | 91,77% (5506/6000) | 98,97% (5108/5161) |
| FAR tại 0,363 | 0,067% (2/3000) | 0,077% (2/2602) |
| FRR tại 0,363 | 16,40% (492/3000) | 1,99% (51/2559) |
| Accuracy tại 0,434 (mặc định cửa) | 90,70% (5442/6000) | 97,73% (5044/5161) |
| FAR tại 0,434 (mặc định cửa) | 0,000% (0/3000) | 0,000% (0/2602) |
| FRR tại 0,434 (mặc định cửa) | 18,60% (558/3000) | 4,57% (117/2559) |
| Accuracy tại 0,700 (ngưỡng cũ) | 65,55% (3933/6000) | 68,49% (3535/5161) |
| FAR tại 0,700 (ngưỡng cũ) | 0,000% (0/3000) | 0,000% (0/2602) |
| FRR tại 0,700 (ngưỡng cũ) | 68,90% (2067/3000) | 63,54% (1626/2559) |

FAR là tỉ lệ cặp khác người bị nhận (người lạ được chấp nhận). FRR là tỉ lệ cặp cùng người bị từ chối.

### Từng fold, luật lỗi = không khớp

| Fold | Ngưỡng chọn trên 9 fold kia | Accuracy fold kiểm | Đúng / tổng |
| ---: | ---: | ---: | ---: |
| 0 | 0,3343 | 92,67% | 556/600 |
| 1 | 0,3343 | 90,50% | 543/600 |
| 2 | 0,3343 | 90,17% | 541/600 |
| 3 | 0,3343 | 91,33% | 548/600 |
| 4 | 0,3367 | 92,83% | 557/600 |
| 5 | 0,3343 | 92,83% | 557/600 |
| 6 | 0,3443 | 91,33% | 548/600 |
| 7 | 0,3343 | 93,67% | 562/600 |
| 8 | 0,3101 | 91,33% | 548/600 |
| 9 | 0,3101 | 91,33% | 548/600 |

### Từng fold, chỉ cặp có mặt

| Fold | Ngưỡng | Accuracy | Đúng / tổng |
| ---: | ---: | ---: | ---: |
| 0 | 0,3343 | 99,23% | 517/521 |
| 1 | 0,3343 | 99,60% | 504/506 |
| 2 | 0,3343 | 98,25% | 506/515 |
| 3 | 0,3343 | 98,83% | 508/514 |
| 4 | 0,3367 | 99,24% | 519/523 |
| 5 | 0,3343 | 99,63% | 533/535 |
| 6 | 0,3443 | 97,87% | 506/517 |
| 7 | 0,3343 | 99,23% | 516/520 |
| 8 | 0,3101 | 99,40% | 497/500 |
| 9 | 0,3101 | 98,82% | 504/510 |

## Phân bố độ giống

Chỉ cặp cả hai ảnh có đúng một mặt. Mỗi cặp một điểm cosine. Histogram là `similarity_hist.png`.

| | Cùng người | Khác người |
| --- | ---: | ---: |
| n | 2559 | 2602 |
| Trung bình | 0,6506 | 0,0837 |
| Độ lệch chuẩn mẫu | 0,1243 | 0,0903 |
| Min | -0,1502 | -0,2328 |
| Phân vị 1% | 0,2636 | -0,1245 |
| 5% | 0,4424 | -0,0626 |
| 25% | 0,5843 | 0,0245 |
| Trung vị | 0,6647 | 0,0806 |
| 75% | 0,7330 | 0,1447 |
| 95% | 0,8215 | 0,2310 |
| 99% | 0,8806 | 0,2984 |
| 99,9% | 0,9385 | 0,3508 |
| Max | 0,9505 | 0,4035 |

Cặp cùng người có điểm ≤ điểm người lạ cao nhất: 74. Cặp khác người có điểm ≥ điểm người quen thấp nhất: 2588.

## 0,434, 0,363 và ngưỡng cũ 0,70

0,363 là ngưỡng cosine OpenCV công bố cho SFace trên LFW ảnh–ảnh, và là sàn `pick_threshold`. 0,434 là ngưỡng cửa khi chưa có `FACE_THRESHOLD` và chưa có `threshold.json`: nhận nhầm người lạ nặng hơn từ chối chủ nhà (chủ nhà vẫn mở được bằng nút trên web). Số này được chốt từ lần đo LFW: người lạ cao nhất cộng biên 0,03, làm tròn 3 chữ số, không thấp hơn sàn 0,363. Ghi chú cũ trong `engine.py`: mức 0,50 vẫn nhận một người lạ cùng webcam có điểm 0,59. Con số 0,59 đó **không** phải số đo của lần chạy LFW này, và nó cao hơn 0,434, nên cần đo lại tập người lạ cùng webcam. 0,700 là ngưỡng mặc định trước lần chốt này, vẫn được đo ở dưới để so sánh.

Trên cặp LFW đã có đúng một mặt, ngưỡng 0,363 có accuracy 98,97% (5108/5161), FAR 0,077% (2/2602), FRR 1,99% (51/2559). Ngưỡng 0,434 có accuracy 97,73% (5044/5161), FAR 0,000% (0/2602), FRR 4,57% (117/2559). Điểm người lạ cao nhất đo được là 0,4035; điểm người quen thấp nhất là -0,1502.

Nâng từ 0,363 lên 0,434 làm FAR giảm từ 0,077% (2/2602) xuống 0,000% (0/2602) và làm FRR tăng từ 1,99% (51/2559) lên 4,57% (117/2559). Phần giảm FAR là phần an ninh mua được trên LFW; phần tăng FRR là phần tiện bị mất (chủ nhà bị từ chối ở nhiều khung hơn, trước cả luật 5/7). 0,434 nằm cao hơn điểm người lạ LFW cao nhất 0,030 điểm. 0,363 nằm dưới điểm người lạ cao nhất 0,041 điểm, nên vẫn có cặp khác người vượt ngưỡng này (0,077% (2/2602)).

Ước lượng 5/7 ở mục sau, với khung độc lập và chỉ những khung đã có mặt: tại 0,363, FAR hiệu dụng là 5,63e-13% và FRR hiệu dụng là 0,026%; tại 0,434, FAR hiệu dụng là 0% và FRR hiệu dụng là 0,291%; tại 0,700 (ngưỡng cũ), FAR hiệu dụng là 0% nhưng FRR hiệu dụng là 93,41% (mỗi khung chỉ còn TAR 36,46%, nên hiếm khi đủ 5 khung).

## Luật 5/7 — ước lượng lý thuyết

Cửa không mở vì một khung. Trong 7 khung gần nhất phải có ít nhất 5 khung khớp **cùng một** người, điểm ≥ ngưỡng (`Decider`, `FACE_VOTES` / `FACE_WINDOW`). Khung không có đúng một mặt không được bỏ phiếu.

Số dưới đây **không** đo trên video LFW. LFW không có chuỗi khung. Đây là mô hình nhị thức: mỗi khung độc lập, một danh tính đã đăng ký, xác suất một khung vượt ngưỡng bằng FAR (người lạ) hoặc TAR (người quen) của **cặp đã có mặt** ở bảng trên. Công thức:

P(X ≥ 5) = Σ_{k=5}^{7} C(7, k) p^k (1 − p)^{7 − k}, X ~ Binomial(7, p).

Khung thật thường tương quan (cùng người, cùng ánh sáng), nên đuôi FAR thực có thể cao hơn ước lượng độc lập này. Không có hệ số tương quan đo được trong lần chạy này, nên không báo một số đã chỉnh tương quan.

| Ngưỡng | p = FAR ảnh | FAR hiệu dụng 5/7 | p = TAR ảnh | FRR hiệu dụng 5/7 |
| --- | ---: | ---: | ---: | ---: |
| 0,363 (sàn SFace) | 0,077% | 5,63e-13% | 98,01% | 0,026% |
| 0,434 (mặc định cửa) | 0% | 0% | 95,43% | 0,291% |
| 0,700 (ngưỡng cũ) | 0% | 0% | 36,46% | 93,407% |

## Ngưỡng cửa

Ngưỡng cửa đang dùng: **0,434**.

Luật lấy từ `yolohome.face.evaluate.pick_threshold`, không bịa thêm một tiêu chí mới: FAR mục tiêu 0 trên điểm người lạ, cộng biên 0,03, không thấp hơn sàn SFace 0,363, làm tròn 3 chữ số thập phân. Điểm người lạ dùng ở đây là cosine của cặp LFW đã có đúng một mặt (khung mà cửa thực sự chấm điểm). Người lạ cao nhất là 0,403528. Cộng 0,000001 được 0,403529, cộng biên 0,03 được 0,433529, rồi lấy max với sàn 0,363 và làm tròn 3 chữ số ra **0,434**. Trên đúng các cặp đã dùng để đặt ngưỡng, FAR = 0,000% (0/2602) và FRR = 4,57% (117/2559). FAR bằng 0 ở dòng này là hệ quả của công thức, vì ngưỡng nằm trên mọi người lạ của tập đó.

Khi mỗi fold tự chọn ngưỡng trên 9 fold kia, FAR trung bình trên fold giấu là 0,036% và FRR trung bình là 4,46%. Đó là ước lượng trong LFW của chính luật này, không còn FAR = 0 theo cách xây.

Ngưỡng mặc định của cửa (`DEFAULT_THRESHOLD`) là **0,434**. Đó là mức luật hiệu chỉnh ở trên chọn trên LFW: người lạ cao nhất 0,4035 cộng biên 0,03, làm tròn 3 chữ số, không thấp hơn sàn 0,363. `FACE_THRESHOLD` trong `.env` và `threshold.json` vẫn thắng số này. Luật 5/7 khung và sàn 0,363 không đổi.

So với ngưỡng cũ 0,700 trên cùng cặp đã có mặt, 0,434 có FRR thấp hơn 58,97 điểm phần trăm (0,700 từ chối 63,54% (1626/2559), ngưỡng cửa từ chối 4,57% (117/2559)). FAR của 0,700 trên tập đã có mặt là 0,000% (0/2602); FAR 10 fold của luật là 0,036%. 0,700 cách người lạ cao nhất 0,296 điểm, trong khi 0,434 chỉ giữ biên 0,03.

Cần đo lại người lạ cùng webcam trước khi coi 0,434 là ngưỡng của phòng demo. Ghi chú cũ có một người lạ cùng webcam đạt 0,59, cao hơn 0,434; LFW không đo tập đó. Chạy `python -m yolohome.face.evaluate` sau khi chụp ảnh test. Nếu `.env` không ghi `FACE_THRESHOLD`, số trong `threshold.json` được dùng thay cho 0,434. Không lấy 0,363 làm ngưỡng cửa: luật đã nâng lên 0,434.

### Kiểm chéo luật đó

Mỗi fold chọn ngưỡng chỉ từ người lạ của 9 fold kia, rồi đo fold còn lại. FAR trên cả tập ở ngưỡng 0,434 bằng 0 vì cách đặt ngưỡng, không dùng làm bằng chứng tổng quát. Bảng này mới là FAR/FRR khi ngưỡng không được nhìn fold kiểm.

Trung bình 10 fold: accuracy 97,77% ± 0,99%, FAR 0,036% ± 0,115%, FRR 4,46% ± 2,07%.

| Fold | Ngưỡng | Accuracy | FAR | FRR |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 0,434 | 97,89% | 0,00% (0/261) | 4,23% (11/260) |
| 1 | 0,434 | 98,81% | 0,00% (0/261) | 2,45% (6/245) |
| 2 | 0,434 | 96,31% | 0,00% (0/265) | 7,60% (19/250) |
| 3 | 0,434 | 96,69% | 0,00% (0/260) | 6,69% (17/254) |
| 4 | 0,434 | 97,71% | 0,00% (0/262) | 4,60% (12/261) |
| 5 | 0,391 | 99,07% | 0,36% (1/276) | 1,54% (4/259) |
| 6 | 0,434 | 96,52% | 0,00% (0/258) | 6,95% (18/259) |
| 7 | 0,434 | 98,46% | 0,00% (0/254) | 3,01% (8/266) |
| 8 | 0,434 | 98,60% | 0,00% (0/249) | 2,79% (7/251) |
| 9 | 0,434 | 97,65% | 0,00% (0/256) | 4,72% (12/254) |

## Hạn chế

- LFW là ảnh chân dung công khai, gần như một mặt lớn giữa khung, không phải webcam hành lang. Người lạ cùng camera, cùng ngày, có thể sát hơn phân bố ở đây.
- Cửa so khung với **mẫu trung bình** (và mẫu kính nếu có), không so ảnh với ảnh. Benchmark này cố ý là ảnh với ảnh, vì đó là giao thức LFW và là cách ngưỡng 0,363 được định nghĩa.
- Cặp LFW dùng lại ảnh, nên 10 fold không phải 10 mẫu độc lập hoàn toàn. Độ lệch chuẩn vẫn là độ lệch của 10 fold đúng giao thức, không phải sai số của một thí nghiệm ảnh mới hoàn toàn.
- Ước lượng 5/7 giả định khung độc lập và một danh tính. Nhiều người trong nhà làm FAR định danh cao hơn FAR xác minh một-một, vì kẻ lạ chỉ cần sát một mẫu. Lần chạy này không có gallery nhiều người.
- Benchmark không ghi `.env` và không ghi `threshold.json`. Hằng số cửa lúc chạy là `DEFAULT_THRESHOLD` = 0,434 và sàn `SFACE_LFW_THRESHOLD` = 0,363. Nếu có biến môi trường hoặc file, cửa dùng số đó, không dùng hằng số. Luật mở cửa vẫn là 5 khung khớp trong 7 khung.

Biểu đồ: `roc.png` (ROC đủ cặp và chỉ cặp có mặt), `similarity_hist.png`. Số máy đọc được nằm ở `lfw_metrics.json`.
