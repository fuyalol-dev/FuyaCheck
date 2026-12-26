"""FuyaCheck local desktop UI. Standard library; no network or background scanning."""
import json
import os
import sys
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from scanner import scan, VERSION
from ui_results import index_report, match_lines, module_lines, runtime_lines, coverage_lines, CATEGORIES, CATEGORY_LABELS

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
        self.events=queue.Queue()
        self.cancelled=threading.Event()
        self.busy=False
        self.report=None
        self.index=None
        self.current_view="matches"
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
        self.label(hero,"01  •  Tek tuşla otomatik Minecraft taraması",16,TEXT,True).pack(anchor="w")
        self.label(hero,"Minecraft profilleri, İndirilenler, Masaüstü ve erişilebilir yerel sabit disklerde JAR'lar otomatik aranır.",11,TEXT,wraplength=930).pack(anchor="w",pady=(7,5))
        self.label(hero,"JAR sınıfları, gömülü arşivler, modül ve bilinen istemci adları incelenir. Açık Minecraft işlemindeki agent ve modül göstergeleri kontrol edilir.",10,MUTED,wraplength=930).pack(anchor="w",pady=(0,5))
        self.label(hero,"Diğer kullanıcılar, sistem ve tarayıcı klasörleri, özel belge içerikleri, ağ diskleri ve bağlantılar atlanır. Rapor yalnızca sabit göstergeler ve ilgili JAR özeti içerir; otomatik gönderim ve ban yok.",10,GREEN,wraplength=930).pack(anchor="w",pady=(0,5))
        self.label(hero,"Aşağıdaki düğmeye basarak bu yerel ve salt okunur taramaya izin verirsin. İstediğin an iptal edebilirsin.",10,AMBER,wraplength=930).pack(anchor="w")
        scanbox=self.card(main);scanbox.pack(fill="x",pady=(0,12))
        self.label(scanbox,"02  •  Tarama durumu",15,TEXT,True).pack(anchor="w")
        pr=tk.Frame(scanbox,bg=PANEL);pr.pack(fill="x",pady=(7,6))
        self.status_label=self.label(pr,size=10,color=MUTED);self.status_label.configure(textvariable=self.status);self.status_label.pack(side="left",fill="x",expand=True)
        self.pctlabel=self.label(pr,"0%",10,BLUE,True);self.pctlabel.pack(side="right")
        ttk.Progressbar(scanbox,style="Fuya.Horizontal.TProgressbar",variable=self.percent,maximum=100).pack(fill="x",pady=(0,10))
        buttons=tk.Frame(scanbox,bg=PANEL);buttons.pack(fill="x")
        self.start_btn=self.button(buttons,"Onayla ve taramayı başlat",self.start);self.start_btn.pack(side="left")
        self.cancel_btn=self.button(buttons,"İptal",self.cancel,"secondary");self.cancel_btn.pack(side="left",padx=8);self.cancel_btn.configure(state="disabled")
        self.save_btn=self.button(buttons,"Raporu kaydet (JSON)",self.save,"secondary");self.save_btn.pack(side="right");self.save_btn.configure(state="disabled")
        results=self.card(main);results.pack(fill="both",expand=True,pady=(0,12))
        self.label(results,"03  •  Bulgular ve şeffaf rapor",15,TEXT,True).pack(anchor="w")
        self.result_head=self.label(results,"Henüz rapor yok",12,MUTED,True);self.result_head.pack(anchor="w",pady=(6,7))
        cards=tk.Frame(results,bg=PANEL);cards.pack(fill="x",pady=(0,8))
        self.view_buttons={}
        self.view_labels={"matches":"Hile Eşleşmesi","modules":"Hile Modülleri","live":"Açık Hileler","coverage":"İncelenen JAR"}
        for i,(key,color) in enumerate([("matches",RED),("modules",AMBER),("live",BRIGHT),("coverage",GREEN)]):
            cards.grid_columnconfigure(i,weight=1,uniform="cards")
            b=tk.Button(cards,text=self.view_labels[key]+"\n—",font=("Segoe UI",12,"bold"),
                        bg="#0B1324",fg=color,relief="flat",activebackground="#234C72",activeforeground=TEXT,
                        borderwidth=0,highlightbackground=LINE,highlightthickness=1,padx=6,pady=8,
                        command=lambda key=key:self.show_view(key),cursor="hand2",state="disabled")
            b.grid(row=0,column=i,sticky="nsew",padx=(0,5));self.view_buttons[key]=b
        nav=tk.Frame(results,bg=PANEL);nav.pack(fill="x",pady=(0,8))
        self.category_buttons={}
        for key in (None,*CATEGORIES):
            b=tk.Button(nav,text="Tümü" if key is None else CATEGORY_LABELS[key],font=("Segoe UI",9,"bold"),
                        bg="#24354C",fg=TEXT,activebackground="#1766A0",activeforeground=TEXT,relief="flat",
                        borderwidth=0,padx=8,pady=6,command=lambda key=key:self.show_view("modules",key),state="disabled")
            b.pack(side="left",padx=(0,4));self.category_buttons[key]=b
        self.raw_button=self.button(nav,"Tam rapor",lambda:self.show_view("raw"),"ghost")
        self.raw_button.pack(side="right");self.raw_button.configure(state="disabled")
        area=tk.Frame(results,bg=PANEL);area.pack(fill="both",expand=True)
        self.preview=tk.Text(area,height=8,bg="#0B1324",fg="#CDD9EB",font=("Consolas",10),relief="flat",wrap="word",padx=10,pady=8,highlightbackground=LINE,highlightthickness=1)
        sb=tk.Scrollbar(area,command=self.preview.yview);self.preview.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y");self.preview.pack(side="left",fill="both",expand=True)
        self.set_preview("Rapor burada görünecek. Dosya yolları, hesap kimliği, işlem komut satırı, IP veya kişisel veriler rapora eklenmez. İmza bulunmaması hilesiz olduğunu kanıtlamaz.")
        footer=tk.Frame(self.root,bg=BG,padx=24,pady=10);footer.pack(fill="x")
        self.label(footer,"AÇIK KAYNAK ÖN SÜRÜM  •  Yerel sonuçlar • Otomatik ban yok",9,MUTED,True,BG).pack(side="left")
        self.label(footer,"Gizlilik önce.",9,GREEN,True,BG).pack(side="right")

    def set_preview(self,text):
        self.preview.configure(state="normal")
        self.preview.delete("1.0","end");self.preview.insert("1.0",text)
        for i,line in enumerate(text.splitlines(),1):
            if line.startswith("•"):self.preview.tag_add("finding",f"{i}.0",f"{i}.end")
            elif line and line==line.upper() and not line.startswith(" "):self.preview.tag_add("heading",f"{i}.0",f"{i}.end")
        self.preview.tag_configure("finding",foreground=AMBER)
        self.preview.tag_configure("heading",foreground=BLUE,font=("Consolas",10,"bold"))
        self.preview.configure(state="disabled");self.preview.yview_moveto(0)

    def start(self):
        if self.busy:return
        self.busy=True;self.report=None;self.index=None;self.cancelled.clear()
        self.start_btn.configure(state="disabled");self.cancel_btn.configure(state="normal");self.save_btn.configure(state="disabled")
        self.percent.set(0);self.pctlabel.configure(text="0%");self.result_head.configure(text="İnceleniyor…",fg=BLUE)
        for key,button in self.view_buttons.items():
            button.configure(text=self.view_labels[key]+"\n—",state="disabled",bg="#0B1324")
        for key,button in self.category_buttons.items():
            button.configure(text="Tümü" if key is None else CATEGORY_LABELS[key],state="disabled")
        self.raw_button.configure(state="disabled")
        self.set_preview("Otomatik tarama devam ediyor. Sonuçlar sadece bu cihazda hazırlanıyor.")
        def worker():
            try:
                result=scan(None,True,lambda msg,p:self.events.put(("progress",msg,p)),self.cancelled.is_set,automatic=True)
                self.events.put(("done",result))
            except Exception:
                self.events.put(("error","Tarama tamamlanamadı. Erişim kısıtını kontrol et."))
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
        self.busy=False;self.start_btn.configure(state="normal");self.cancel_btn.configure(state="disabled")

    def render(self,r):
        label,color={"known_signature":("Doğrulanmış katalog eşleşmesi • Yetkili incelemesi",RED),
                     "review":("Hile göstergeleri bulundu • İnceleme gerekli",AMBER),
                     "unverified":("Sonuç sınırlı • Doğrulama gerekli",BRIGHT),
                     "no_verified_match":("Doğrulanmış eşleşme yok • Kesin temizlik kanıtı değil",GREEN)}[r["classification"]]
        self.result_head.configure(text=label,fg=color)
        self.report=r;self.index=index_report(r)
        counts={"matches":self.index["matches"],"modules":self.index["module_count"],
                "live":self.index["live_count"],"coverage":r["coverage"]["files_scanned"]}
        for key,button in self.view_buttons.items():
            button.configure(text=f"{self.view_labels[key]}\n{counts[key]}",state="normal")
        for key,b in self.category_buttons.items():
            title="Tümü" if key is None else CATEGORY_LABELS[key]
            count=self.index["module_count"] if key is None else len(self.index["modules"].get(key,{}))
            b.configure(text=f"{title} ({count})",state="normal")
        self.raw_button.configure(state="normal")
        self.status.set("Tamamlandı • Hiçbir veri gönderilmedi");self.percent.set(100);self.pctlabel.configure(text="100%")
        self.show_view("matches");self.save_btn.configure(state="normal")

    def show_view(self,key,category=None):
        if not self.index or not self.report:return
        self.current_view=key;self.current_category=category
        for name,button in self.view_buttons.items():
            button.configure(bg="#193B56" if key==name else "#0B1324")
        for name,button in self.category_buttons.items():
            button.configure(bg="#1766A0" if key=="modules" and category==name else "#24354C")
        if key=="matches":lines=match_lines(self.index)
        elif key=="modules":lines=module_lines(self.index,category)
        elif key=="live":lines=runtime_lines(self.index)
        elif key=="coverage":lines=coverage_lines(self.report)
        else:lines=json.dumps(self.report,ensure_ascii=False,indent=2).splitlines()
        self.set_preview("\n".join(lines))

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
        # Synthetic data only: exercise actual card/category actions in packaged Windows UI.
        fixture={"classification":"review","coverage":{"files_scanned":1},"jars":[{"sha256":"a"*64,"verdict":"review","signals":["module_identifier_match"],"mod_ids":[],
                 "deep_scan":{"findings":[{"module":"KillAura","category":"Combat","confidence":"contextual_indicator","evidence":{"class_name":1}},
                                          {"module":"Fly","category":"Movement","confidence":"identifier_only","evidence":{"generic_constant_pool":1}}]}}],
                 "process":{"status":"ok","matched":1,"named_indicators":[{"name":"MeteorClient","source":"startup_agent","count":1}]}}
        app.render(fixture)
        assert "Hile Eşleşmesi" in app.view_buttons["matches"].cget("text")
        assert "KillAura" in app.preview.get("1.0","end")
        app.view_buttons["modules"].invoke()
        app.category_buttons["Movement"].invoke()
        assert "Fly" in app.preview.get("1.0","end") and "KillAura" not in app.preview.get("1.0","end")
        app.category_buttons["Combat"].invoke()
        assert "KillAura" in app.preview.get("1.0","end") and "Fly" not in app.preview.get("1.0","end")
        app.view_buttons["live"].invoke()
        assert "MeteorClient" in app.preview.get("1.0","end") and "KillAura" not in app.preview.get("1.0","end")
        root.after(150,root.destroy)
    root.mainloop()
