"""FuyaCheck local desktop UI. Standard library; no network or background scanning."""
import json
import os
import sys
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scanner import scan, validate_root, VERSION

BG="#0A101D"; PANEL="#111C2E"; LINE="#233651"; TEXT="#F4F8FF"; MUTED="#A3B3CD"
BLUE="#38BDF8"; BRIGHT="#60A5FA"; GREEN="#49D9AE"; AMBER="#F9C56B"; RED="#FF858E"

def default_folder():
    if os.name == "nt":
        return str(Path(os.environ.get("APPDATA", str(Path.home()))) / ".minecraft")
    return str(Path.home()/".minecraft")

class FuyaCheck:
    def __init__(self, root):
        self.root=root
        root.title("FuyaCheck | Minecraft Güvenlik Kontrolü")
        root.geometry("980x780")
        root.minsize(820,660)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.folder=tk.StringVar(value=default_folder())
        self.consent=tk.BooleanVar(value=False)
        self.proc=tk.BooleanVar(value=False)
        self.events=queue.Queue()
        self.cancelled=threading.Event()
        self.busy=False
        self.report=None
        self.status=tk.StringVar(value="Hazır • Tarama başlatılmadı")
        self.percent=tk.DoubleVar(value=0)
        self.style=ttk.Style(root); self.style.theme_use("clam")
        self.style.configure("Fuya.Horizontal.TProgressbar", background=BLUE, troughcolor="#24334B", bordercolor=PANEL, lightcolor=BLUE, darkcolor=BLUE, thickness=12)
        self.build()
        self.root.after(100,self.poll)

    def label(self,parent,text="",size=11,color=TEXT,bold=False,bg=PANEL,**kw):
        return tk.Label(parent,text=text,font=("Segoe UI",size,"bold" if bold else "normal"),fg=color,bg=bg,anchor="w",justify="left",**kw)
    def card(self,parent,padx=18,pady=14):
        f=tk.Frame(parent,bg=PANEL,highlightbackground=LINE,highlightthickness=1,padx=padx,pady=pady)
        return f
    def button(self,parent,text,command,kind="primary"):
        colors={"primary":("#0878CE",TEXT),"secondary":("#24354C",TEXT),"ghost":(PANEL,MUTED)}
        b,fg=colors[kind]
        return tk.Button(parent,text=text,command=command,bg=b,fg=fg,activebackground="#1766A0",activeforeground=TEXT,borderwidth=0,relief="flat",font=("Segoe UI",10,"bold"),padx=16,pady=10,cursor="hand2",disabledforeground="#7C8DA7")

    def build(self):
        top=tk.Frame(self.root,bg=BG,padx=24,pady=18);top.pack(fill="x")
        mark=tk.Canvas(top,width=48,height=50,bg=BG,highlightthickness=0)
        mark.pack(side="left",padx=(0,13))
        mark.create_polygon(24,2,45,10,43,31,24,48,5,31,3,10,fill="#1767A8",outline=BLUE,width=2)
        mark.create_line(13,24,20,32,35,17,fill="#E6F7FF",width=4,capstyle="round",joinstyle="round")
        title=tk.Frame(top,bg=BG);title.pack(side="left",fill="x",expand=True)
        self.label(title,"FUYA CHECK",23,TEXT,True,BG).pack(anchor="w")
        self.label(title,"FUYAMC NETWORK  /  Oyuncu doğrulaması",10,MUTED,False,BG).pack(anchor="w")
        self.label(top,"YEREL TARAMA  •  "+VERSION,10,GREEN,True,BG).pack(side="right")
        main=tk.Frame(self.root,bg=BG,padx=24);main.pack(fill="both",expand=True)
        hero=self.card(main);hero.pack(fill="x",pady=(0,12))
        self.label(hero,"01  •  Minecraft kontrolü",16,TEXT,True).pack(anchor="w")
        self.label(hero,"Yalnızca seçtiğin oyun klasörünü ve izin verirsen ilgili açık Minecraft işlemini inceler.",10,MUTED).pack(anchor="w",pady=(5,10))
        row=tk.Frame(hero,bg=PANEL);row.pack(fill="x")
        ent=tk.Entry(row,textvariable=self.folder,bg="#0B1324",fg=TEXT,insertbackground=TEXT,relief="flat",font=("Segoe UI",11),highlightbackground=LINE,highlightthickness=1)
        ent.pack(side="left",fill="x",expand=True,ipady=10,padx=(0,8))
        self.button(row,"Klasör seç",self.choose,"secondary").pack(side="right")
        chk=tk.Checkbutton(hero,variable=self.consent,text="Seçili Minecraft klasöründeki mods / versions JAR dosyalarının okunmasına izin veriyorum.",bg=PANEL,fg=TEXT,selectcolor="#20334A",activebackground=PANEL,activeforeground=TEXT,anchor="w",font=("Segoe UI",10),wraplength=870)
        chk.pack(anchor="w",pady=(10,0));self.consent_checkbox=chk
        chk2=tk.Checkbutton(hero,variable=self.proc,text="İsteğe bağlı: Bu klasöre ait açık Minecraft işleminin JVM agent işaretlerini ve modül sayılarını kontrol et.",bg=PANEL,fg=MUTED,selectcolor="#20334A",activebackground=PANEL,activeforeground=TEXT,anchor="w",font=("Segoe UI",10),wraplength=870)
        chk2.pack(anchor="w",pady=(3,0));self.proc_checkbox=chk2
        self.label(hero,"Belgeler, sohbetler, hesap dosyaları, şifreler, tarayıcılar ve diğer işlemler taranmaz. Rapor otomatik gönderilmez.",9,GREEN,False,wraplength=875).pack(anchor="w",pady=(9,0))
        scanbox=self.card(main);scanbox.pack(fill="x",pady=(0,12))
        self.label(scanbox,"02  •  Tarama durumu",15,TEXT,True).pack(anchor="w")
        pr=tk.Frame(scanbox,bg=PANEL);pr.pack(fill="x",pady=(7,6))
        self.status_label=self.label(pr,size=10,color=MUTED);self.status_label.configure(textvariable=self.status);self.status_label.pack(side="left",fill="x",expand=True)
        self.pctlabel=self.label(pr,"0%",10,BLUE,True);self.pctlabel.pack(side="right")
        ttk.Progressbar(scanbox,style="Fuya.Horizontal.TProgressbar",variable=self.percent,maximum=100).pack(fill="x",pady=(0,10))
        buttons=tk.Frame(scanbox,bg=PANEL);buttons.pack(fill="x")
        self.start_btn=self.button(buttons,"Taramayı başlat",self.start);self.start_btn.pack(side="left")
        self.cancel_btn=self.button(buttons,"İptal",self.cancel,"secondary");self.cancel_btn.pack(side="left",padx=8);self.cancel_btn.configure(state="disabled")
        self.save_btn=self.button(buttons,"Raporu kaydet (JSON)",self.save,"secondary");self.save_btn.pack(side="right");self.save_btn.configure(state="disabled")
        results=self.card(main);results.pack(fill="both",expand=True,pady=(0,12))
        self.label(results,"03  •  Bulgular ve şeffaf rapor",15,TEXT,True).pack(anchor="w")
        self.result_head=self.label(results,"Henüz rapor yok",12,MUTED,True);self.result_head.pack(anchor="w",pady=(6,7))
        cards=tk.Frame(results,bg=PANEL);cards.pack(fill="x",pady=(0,8))
        self.count_labels=[]
        for i,(title,color) in enumerate([("İmza eşleşmesi",RED),("İnceleme",AMBER),("Bilinmiyor",BRIGHT),("Onaylı",GREEN)]):
            cards.grid_columnconfigure(i,weight=1,uniform="cards")
            c=tk.Frame(cards,bg="#0B1324",padx=10,pady=6,highlightbackground=LINE,highlightthickness=1);c.grid(row=0,column=i,sticky="nsew",padx=(0,5))
            self.label(c,title,9,MUTED,bg="#0B1324").pack(anchor="w")
            val=self.label(c,"—",19,color,True,bg="#0B1324");val.pack(anchor="w");self.count_labels.append(val)
        area=tk.Frame(results,bg=PANEL);area.pack(fill="both",expand=True)
        self.preview=tk.Text(area,height=7,bg="#0B1324",fg="#CDD9EB",font=("Consolas",10),relief="flat",wrap="word",padx=10,pady=8,highlightbackground=LINE,highlightthickness=1)
        sb=tk.Scrollbar(area,command=self.preview.yview);self.preview.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y");self.preview.pack(side="left",fill="both",expand=True)
        self.set_preview("Rapor burada görünecek. Dosya yolları, hesap kimliği, işlem komut satırı, IP veya kişisel veriler rapora eklenmez. İmza bulunmaması hilesiz olduğunu kanıtlamaz.")
        footer=tk.Frame(self.root,bg=BG,padx=24,pady=10);footer.pack(fill="x")
        self.label(footer,"AÇIK KAYNAK ÖN SÜRÜM  •  Yerel sonuçlar • Otomatik ban yok",9,MUTED,True,BG).pack(side="left")
        self.label(footer,"Gizlilik önce.",9,GREEN,True,BG).pack(side="right")

    def set_preview(self,text):
        self.preview.configure(state="normal")
        self.preview.delete("1.0","end");self.preview.insert("1.0",text);self.preview.configure(state="disabled")

    def choose(self):
        if self.busy:return
        folder=filedialog.askdirectory(title="Minecraft oyun klasörünü seç",initialdir=self.folder.get() if Path(self.folder.get()).is_dir() else str(Path.home()))
        if folder:self.folder.set(folder)

    def start(self):
        if self.busy:return
        if not self.consent.get():
            messagebox.showinfo("Onay gerekli","Taramaya başlamadan önce dosya kontrolü için izin kutusunu işaretle.");return
        try: root=validate_root(self.folder.get())
        except (ValueError,OSError) as e:
            messagebox.showerror("Klasör seçimi",str(e));return
        self.busy=True;self.report=None;self.cancelled.clear()
        self.start_btn.configure(state="disabled");self.cancel_btn.configure(state="normal");self.save_btn.configure(state="disabled");self.consent_checkbox.configure(state="disabled");self.proc_checkbox.configure(state="disabled")
        process_enabled=bool(self.proc.get())
        self.percent.set(0);self.pctlabel.configure(text="0%");self.result_head.configure(text="İnceleniyor…",fg=BLUE)
        for label in self.count_labels:label.configure(text="—")
        self.set_preview("Tarama devam ediyor. Sonuçlar sadece bu cihazda hazırlanıyor.")
        def worker():
            try:
                result=scan(str(root),process_enabled,lambda msg,p:self.events.put(("progress",msg,p)),self.cancelled.is_set)
                self.events.put(("done",result))
            except Exception:
                self.events.put(("error","Tarama tamamlanamadı. Dosya kapsamı veya erişim kısıtını kontrol et."))
        threading.Thread(target=worker,daemon=True).start()

    def cancel(self):
        if self.busy:self.cancelled.set();self.status.set("İptal ediliyor…")

    def poll(self):
        try:
            while True:
                data=self.events.get_nowait()
                if data[0]=="progress":
                    self.status.set(data[1]);self.percent.set(data[2]);self.pctlabel.configure(text=f"{data[2]}%")
                elif data[0]=="done":
                    self.finish()
                    if data[1].get("status")=="cancelled":
                        self.status.set("İptal edildi; rapor saklanmadı");self.result_head.configure(text="İptal edildi");self.set_preview("Tarama iptal edildi.");continue
                    self.report=data[1];self.render(self.report)
                elif data[0]=="error":
                    self.finish();self.status.set(data[1]);self.result_head.configure(text="Tarama tamamlanamadı",fg=RED);self.set_preview(data[1])
        except queue.Empty: pass
        self.root.after(100,self.poll)

    def finish(self):
        self.busy=False;self.start_btn.configure(state="normal");self.cancel_btn.configure(state="disabled");self.consent_checkbox.configure(state="normal");self.proc_checkbox.configure(state="normal")

    def render(self,r):
        labels={"known_signature":("Bilinen imza eşleşmesi • Yetkili incelemesi",RED),"review":("İnceleme gerekli • Kesin hile kanıtı değil",AMBER),"unverified":("Sonuç sınırlı • Doğrulama gerekli",BRIGHT),"no_verified_match":("Katalogda eşleşme yok • Kesin temizlik kanıtı değil",GREEN)}
        label,color=labels[r["classification"]];self.result_head.configure(text=label,fg=color)
        for box,key in zip(self.count_labels,("known_signature","review","unclassified","approved")):
            box.configure(text=str(r["counts"][key]))
        self.status.set("Tamamlandı • Hiçbir veri gönderilmedi");self.percent.set(100);self.pctlabel.configure(text="100%")
        self.set_preview(json.dumps(r,ensure_ascii=False,indent=2));self.save_btn.configure(state="normal")

    def save(self):
        if self.report is None:return
        name=filedialog.asksaveasfilename(title="Yerel raporu kaydet",defaultextension=".json",filetypes=[("JSON raporu","*.json")],initialfile="fuyacheck-report.json")
        if not name:return
        try:Path(name).write_text(json.dumps(self.report,ensure_ascii=False,indent=2),encoding="utf-8")
        except OSError:messagebox.showerror("Kaydet","Dosya kaydedilemedi.")

    def close(self):
        if self.busy and not messagebox.askyesno("Kapat","Tarama iptal edilsin ve uygulama kapatılsın mı?"):return
        self.cancelled.set();self.root.destroy()

if __name__=="__main__":
    root=tk.Tk()
    app=FuyaCheck(root)
    if "--smoke-test" in sys.argv:
        root.after(150,root.destroy)
    root.mainloop()
