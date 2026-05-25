import tkinter as tk
from tkinter import messagebox
import cv2
from PIL import Image, ImageTk
from ultralytics import YOLO
import threading
import time
from Google_Sheet import GoogleSheetHelper # Import file google sheet
import serial
import webbrowser
import serial.tools.list_ports 
import urllib.request

class PCBInspectionGUI:
    def __init__(self, window, model_path):
        self.window = window
        self.window.title("Hệ thống Kiểm tra PCB AI")
        self.window.geometry("1100x700") # GIỮ NGUYÊN TỈ LỆ 1100x700
        self.window.configure(bg="#f8f9fa")

        # --- 1. Load Mô hình ---
        self.model = YOLO(model_path)

        self.pass_count = 0
        self.fail_count = 0
        self.total_count = 0
        
        self.class_mapping = {
            'H1': 'Header 1', 'H2': 'Header 2', 'L': 'Led',
            'J': 'Jump', 'TN': 'Heat Sink', 'C1': 'C1', 'C2': 'C2'
        }
        self.required_components = list(self.class_mapping.keys())
        self.component_status_labels = {}
        self.is_checking = False

        # --- 2. Tạo Giao diện ---
        self.create_widgets()

        # Kết nối đến Google Sheet
        self.gsheet = GoogleSheetHelper('ai-recognize-components-on-pcb-724e8bb8544b.json', 'AI recognize components on PCB')

        # --- KẾT NỐI UART  ---
        self.port = "COM4" 
        self.baudrate = 9600
        # try:
        #     self.ser = serial.Serial(self.port, self.baudrate, timeout=1)
        #     print(f"Kết nối thành công {self.port}")
        # except Exception as e:
        #     print(f"Lỗi kết nối UART: {e}")
        #     self.ser = None
    
    # Hàm này chạy khi di chuột VÀO nút
    def on_enter(self, e):
        self.check_btn.config(bg="#0056b3")  # Màu xanh đậm hơn (trông như bị mờ đi/tối đi)

    # Hàm này chạy khi di chuột RA khỏi nút
    def on_leave(self, e):
        self.check_btn.config(bg="#007bff")  # Trả về màu xanh ban đầu

    def open_google_sheet(self):
    
        sheet_url = "https://docs.google.com/spreadsheets/d/1lUqH8J3Yok_UZyBMGaDbynBXvo3UNZ5yTVO9aEWXrho/edit?gid=0#gid=0"
        webbrowser.open(sheet_url)

    def create_widgets(self):
        # 1. Chữ "Camera AI" ở trên đầu (Size 28)
        self.header_label = tk.Label(self.window, text="Camera AI", font=("Arial", 28, "bold"), 
                                     fg="#0056b3", bg="#f8f9fa")
        self.header_label.pack(anchor="nw", padx=30, pady=(10, 2)) # Giảm pady để tiết kiệm không gian

        # Container chính chia làm 2 cột
        content_frame = tk.Frame(self.window, bg="#f8f9fa")
        content_frame.pack(fill=tk.BOTH, expand=True, padx=30, pady=(0, 10))

        # --- CỘT TRÁI: CAMERA + RESULT ---
        left_col = tk.Frame(content_frame, bg="#f8f9fa")
        left_col.pack(side=tk.LEFT, fill=tk.Y)

        # Vùng Camera (Kéo lên sát trên)
        self.cam_container = tk.Frame(left_col, width=640, height=480, bg="black",
                                      highlightbackground="#333", highlightthickness=1) # Viền mỏng hơn
        self.cam_container.pack(pady=(0, 20)) # Giảm pady dưới Camera
        self.cam_container.pack_propagate(False)

        self.camera_label = tk.Label(self.cam_container, bg="black")
        self.camera_label.pack(fill=tk.BOTH, expand=True)
        # Ảnh đen mặc định
        black_img = Image.new('RGB', (640, 480), color='black')
        self.default_img = ImageTk.PhotoImage(black_img)
        self.camera_label.config(image=self.default_img)

        # Dòng kết quả (Cỡ chữ 24)
        self.res_frame = tk.Frame(left_col, bg="#f8f9fa")
        self.res_frame.pack(anchor="w")
        tk.Label(self.res_frame, text="Kết quả:", font=("Arial", 28, "bold"), bg="#f8f9fa").pack(side=tk.LEFT)
        self.result_text = tk.Label(
            self.res_frame, 
            text="CHỜ KIỂM TRA", 
            font=("Arial", 20, "bold"), 
            fg="#aaaaaa",          # Màu xám mờ mờ cho trạng thái chờ
            bg="white",            # Màu nền trắng cho ô kết quả
            width=20,              # Độ rộng cố định của khung
            height=2,              # Độ cao của khung
            relief="sunken",       # Tạo hiệu ứng khung hơi lõm xuống (nhìn chuyên nghiệp hơn)
            borderwidth=2          # Độ dày của viền khung
        )
        self.result_text.pack(side=tk.LEFT, padx=15)

        # Hiển thị thời gian chạy
        self.time_frame = tk.Frame(left_col, bg="#f8f9fa")
        self.time_frame.pack(anchor="w", pady=(10, 0))
        
        tk.Label(self.time_frame, text="Thời gian:", font=("Arial", 20, "bold"), 
                 fg="#000000", bg="#f8f9fa").pack(side=tk.LEFT)
        
        self.timer_lbl = tk.Label(self.time_frame, text="", font=("Arial", 20, "bold"), 
                                  fg="#000000", bg="#f8f9fa")
        self.timer_lbl.pack(side=tk.LEFT, padx=20)

        # --- CỘT PHẢI: LINH KIỆN + THỐNG KÊ (Để to ra) ---
        right_col = tk.Frame(content_frame, bg="#f8f9fa")
        right_col.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(40, 0))

        # Bảng chi tiết linh kiện (To ra theo chiều ngang, co lại chiều dọc)
        comp_group = tk.LabelFrame(right_col, text=" Danh sách linh kiện ", font=("Arial", 15, "bold"), 
                                   bg="white", padx=15, pady=10) # pady nhỏ hơn
        comp_group.pack(fill=tk.X)

        for comp_id, display_name in self.class_mapping.items():
            row = tk.Frame(comp_group, bg="white")
            row.pack(fill=tk.X, pady=6) # pady giữa các linh kiện mỏng hơn
            tk.Label(row, text=f"{display_name}:", font=("Arial", 12), bg="white", width=14, anchor="w").pack(side=tk.LEFT)
            
            lbl_status = tk.Label(row, font=("Arial", 10, "bold"), fg="red", bg="white")
            lbl_status.pack(side=tk.RIGHT)
            self.component_status_labels[comp_id] = lbl_status

        # Bảng thống kê tổng (Để to ra, pady lớn hơn để tách biệt)
        stat_group = tk.LabelFrame(right_col, text=" Thống kê tổng ", font=("Arial", 15, "bold"), 
                                   bg="white", padx=5, pady=10)
        stat_group.pack(fill=tk.X, pady=(15, 0))
        
        self.pass_lbl = self.create_stat_row(stat_group, "Pass:", "green", 0)
        self.fail_lbl = self.create_stat_row(stat_group, "Fail:", "red", 1)
        self.total_lbl = self.create_stat_row(stat_group, "Total:", "black", 2)

        # Nút bấm Checking (To và nổi bật)
       # --- KHU VỰC CÁC NÚT ĐIỀU KHIỂN (Góc dưới bên phải) ---
        # Tạo một khung chứa tổng cho tất cả các nút để dễ quản lý khoảng cách
        controls_container = tk.Frame(right_col, bg="#f8f9fa")
        controls_container.pack(side=tk.BOTTOM, fill=tk.X, pady=(0, 20))

        # 1. Nút KIỂM TRA (Nằm trên cùng của cụm nút)
        self.check_btn = tk.Button(controls_container, text="Kiểm tra", font=("Arial", 20, "bold"), 
                                   bg="#007bff", fg="white", height=1, cursor="hand2",
                                   command=self.start_thread)
        self.check_btn.bind("<Enter>", self.on_enter)
        self.check_btn.bind("<Leave>", self.on_leave)
        self.check_btn.pack(side=tk.TOP, fill=tk.X, pady=(0, 10)) # pady=(0, 10) tạo khoảng cách với hàng nút dưới

        # 2. Frame phụ chứa 2 nút nhỏ nằm cùng một hàng
        bottom_row_frame = tk.Frame(controls_container, bg="#f8f9fa")
        bottom_row_frame.pack(side=tk.TOP, fill=tk.X)

        # Nút Mở Sheets (Bên trái)
        self.sheet_btn = tk.Button(bottom_row_frame, text="Mở Sheets", font=("Arial", 11, "bold"),
                                   bg="#28a745", fg="white", height=2, cursor="hand2",
                                   command=self.open_google_sheet)
        self.sheet_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 5))

        # Nút Thoát (Bên phải)
        self.exit_btn = tk.Button(bottom_row_frame, text="Thoát", font=("Arial", 11, "bold"),
                                  bg="#dc3545", fg="white", height=2, cursor="hand2",
                                  command=self.on_closing)
        self.exit_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(5, 0))

    def update_timer(self):
        if self.is_checking:
            elapsed_time = time.time() - self.start_processing_time
            self.timer_lbl.config(text=f"{elapsed_time:.1f}s")
            # Cập nhật mỗi 100ms (0.1 giây) để nhìn mượt mà hơn
            self.window.after(100, self.update_timer)

    def reset_timer(self):
        self.timer_lbl.config(text="") 
        
    def create_stat_row(self, parent, text, color, r):
        tk.Label(parent, text=text, font=("Arial", 12), bg="white").grid(row=r, column=0, padx=10, pady=6, sticky="w")
        lbl = tk.Label(parent, text="0", font=("Arial", 13, "bold"), fg=color, bg="white")
        lbl.grid(row=r, column=1, padx=15, pady=6, sticky="w")
        return lbl

    
    def start_thread(self):
        if self.is_checking: 
            return
        # Bước 1: Vô hiệu hóa nút bấm ngay lập tức để tránh bấm nhiều lần
        self.is_checking = True
        self.check_btn.config(state=tk.DISABLED, text="ĐANG KẾT NỐI...", bg="gray")
        # Bước 2: Chạy kiểm tra và xử lý trong Thread để không treo giao diện
        threading.Thread(target=self.run_logic, daemon=True).start()
        

    def run_logic(self):
        # --- 1. KIỂM TRA CỔNG COM (UART) ---
        if not hasattr(self, 'ser') or self.ser is None or not self.ser.is_open:
            try:
                # Mỗi lần bấm nút, nó sẽ quét lại và cố gắng mở lại kết nối tới cổng COM5
                self.ser = serial.Serial(self.port, self.baudrate, timeout=1)
                print(f"Kết nối lại thành công {self.port}")
            except Exception as e:
                # Nếu cắm dây rồi mà vẫn lỗi, có khả năng bị đổi sang COM khác (Ví dụ COM4, COM6)
                self.window.after(0, lambda: messagebox.showerror("Lỗi UART", f"Không tìm thấy cổng {self.port}!\nHãy chắc chắn bạn đã cắm dây và kiểm tra lại số cổng COM."))
                self.is_checking = False
                self.check_btn.config(state=tk.NORMAL, text="Kiểm tra", bg="#007bff")
                return

        # --- 2. KIỂM TRA GOOGLE SHEETS (Check mạng) ---
        try:
            # Gửi một lệnh nhẹ để test kết nối tới Google
            self.gsheet.sheet.spreadsheet.fetch_sheet_metadata()
        except Exception:
            self.window.after(0, lambda: messagebox.showerror("Lỗi Google Sheets", "Không thể kết nối với Google Sheets!\nVui lòng kiểm tra kết nối Internet."))
            
            # SỬA: Thêm reset trạng thái và return để DỪNG LẠI
            self.is_checking = False
            self.check_btn.config(state=tk.NORMAL, text="Kiểm tra", bg="#007bff")
            return

        # --- 3. KIỂM TRA CAMERA ---
        #url = "http://192.168.100.225:4747/video"
        url = "http://172.20.10.4:4747/video"
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG) 
        cap.set(cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 1000) 
        
        if not cap or not cap.isOpened():
            if cap: cap.release()
            self.window.after(0, lambda: messagebox.showerror("Lỗi kết nối", "Không thể kết nối với Camera!\n\nVui lòng kiểm tra:\n1. Địa chỉ IP \n2. App Camera\n3. Wi-Fi."))
            self.is_checking = False
            self.check_btn.config(state=tk.NORMAL, text="Kiểm tra", bg="#007bff")
            return
        
        # Kết nối thành công, cập nhật trạng thái
        self.start_processing_time = time.time() # Lưu thời điểm bắt đầu
        self.window.after(0, self.update_timer)  # Chạy hàm cập nhật giao diện
        self.window.after(0, lambda: self.result_text.config(text="ĐANG PHÂN TÍCH...", fg="#ff8c00"))
        self.window.after(0, lambda: self.check_btn.config(text="ĐANG KIỂM TRA..."))

        try:
            # Reset nhãn linh kiện an toàn
            for lbl in self.component_status_labels.values(): 
                self.window.after(0, lambda l=lbl: l.config(text=".....", fg="black"))

            start = time.time()
            history = []
  
            while time.time() - start < 3:
                ret, frame = cap.read()
                if not ret: break
                
                results = self.model(frame, stream=True, conf=0.5, verbose=False)
                frame_data = set()
                annotated_frame = frame.copy() # Mặc định là frame gốc nếu không có kết quả
                for r in results:
                    # --- BƯỚC 1: Vẽ Box và Label lên frame ---
                    annotated_frame = r.plot() 
                    
                    # Thu thập dữ liệu class để kiểm tra logic Pass/Fail
                    for c in r.boxes.cls: 
                        frame_data.add(self.model.names[int(c)])
                history.append(frame_data)

                rgb = cv2.cvtColor(annotated_frame, cv2.COLOR_BGR2RGB)
                img = ImageTk.PhotoImage(Image.fromarray(rgb).resize((640, 480)))
                self.camera_label.config(image=img)
                self.camera_label.image = img
                # self.window.after(0, self.update_camera_ui, img)

            cap.release()
            
            # --- TỔNG HỢP KẾT QUẢ ---
            final_detected = []
            for comp in self.required_components:
                count = sum(1 for f in history if comp in f)
                lbl = self.component_status_labels[comp]
                if count >= 20: 
                    final_detected.append(comp)
                    # Cập nhật UI an toàn
                    self.window.after(0, lambda l=lbl: l.config(text="V", fg="green"))
                else:
                    # Cập nhật UI an toàn
                    self.window.after(0, lambda l=lbl: l.config(text="X", fg="red")) 

            # --- KIỂM TRA KẾT QUẢ CUỐI & UART ---
            is_success = len(final_detected) == len(self.required_components)
            
            if is_success:
                self.pass_count += 1
                self.window.after(0, lambda: self.result_text.config(text="Đủ linh kiện", fg="green"))
                if hasattr(self, 'ser') and self.ser and self.ser.is_open:
                    self.ser.write(b'1')
            else:
                self.fail_count += 1
                self.window.after(0, lambda: self.result_text.config(text="Thiếu linh kiện", fg="red") )
                if hasattr(self, 'ser') and self.ser and self.ser.is_open:
                    self.ser.write(b'0')
            
            # Cập nhật thống kê số lượng lên UI
            self.window.after(0, lambda: self.pass_lbl.config(text=str(self.pass_count)))
            self.window.after(0, lambda: self.fail_lbl.config(text=str(self.fail_count)))
            self.window.after(0, lambda: self.total_lbl.config(text=str(self.pass_count + self.fail_count)))
            
            # Cập nhật Google Sheet (Hàm này không ảnh hưởng UI nên chạy trực tiếp được)
            result_status = "Đủ linh kiện" if is_success else "Thiếu linh kiện"
            self.gsheet.update_inspection_result(final_detected, result_status)

        except Exception as e:
            print(f"Lỗi: {e}")
            # Hiện lỗi an toàn
            self.window.after(0, lambda: messagebox.showerror("Lỗi", f"Phát sinh lỗi: {e}"))
        finally:
            # Luôn mở lại nút bấm
            self.is_checking = False
            self.check_btn.config(state=tk.NORMAL, text="Kiểm tra", bg="#007bff")
    
    # Thêm hàm này vào trong class PCBInspectionGUI
    def on_closing(self):
        if hasattr(self, 'ser') and self.ser and self.ser.is_open:
            self.ser.close()
        self.window.destroy()
    
    # # --- HÀM XỬ LÝ LỖI KẾT NỐI (Chạy trên luồng chính) ---
    # def handle_connection_error(self):
    #     messagebox.showerror("Lỗi kết nối", "Không thể kết nối với Camera!\n\nVui lòng kiểm tra:\n1. Địa chỉ IP \n2. App Camera\n3. Wi-Fi.")
    #     self.reset_ui_state()

    # --- HÀM CẬP NHẬT ẢNH CAMERA (Chạy trên luồng chính) ---
    # def update_camera_ui(self, img):
    #     self.camera_label.config(image=img)
    #     self.camera_label.image = img

    # --- HÀM RESET TRẠNG THÁI GIAO DIỆN ---
    # def reset_ui_state(self):
    #     self.is_checking = False
    #     self.check_btn.config(state=tk.NORMAL, text="Kiểm tra", bg="#007bff")

if __name__ == "__main__":
    root = tk.Tk()
    app = PCBInspectionGUI(root, "best (1).pt") 
    # Khi người dùng nhấn dấu [X] để tắt, hãy chạy hàm on_closing trước khi biến mất"
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()