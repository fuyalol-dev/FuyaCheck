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
from deep_scan import CATALOG, AMBIGUOUS
from ui_results import index_report, match_lines, module_lines, runtime_lines, coverage_lines, CATEGORIES, CATEGORY_LABELS

BG="#151719"; PANEL="#1D1F21"; LINE="#343638"; TEXT="#E9EBED"; MUTED="#A2A6AA"
BLUE="#CED1D3"; BRIGHT="#BAC3CA"; GREEN="#78BB97"; AMBER="#D3AF7B"; RED="#E28A86"
SURFACE="#191B1D"; ACTIVE="#373A3C"; BUTTON="#2A2D30"

def default_folder():
    if os.name == "nt":
        return str(Path(os.environ.get("APPDATA", str(Path.home()))) / ".minecraft")
    return str(Path.home()/".minecraft")

class FuyaCheck:
    def __init__(self, root):
        self.root=root
        root.title("FuyaCheck | Minecraft Güvenlik Kontrolü")
        root.geometry("1120x720")
        root.minsize(960,610)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.events=queue.Queue()
        self.cancelled=threading.Event()
        self.busy=False
        self.report=None
        self.index=None
        self.current_view="matches"
        self.current_category=None
        self.table_rows=[]
        self.table_columns=[]
        self.search=tk.StringVar(value="")
        self.status=tk.StringVar(value="Hazır • Tarama başlatılmadı")
        self.percent=tk.DoubleVar(value=0)
        self.style=ttk.Style(root); self.style.theme_use("clam")
        self.style.configure("Fuya.Horizontal.TProgressbar", background="#A3A9AD", troughcolor="#292B2D", bordercolor=PANEL, lightcolor="#A3A9AD", darkcolor="#A3A9AD", thickness=5)
        self.style.configure("Audit.Treeview",background=SURFACE,fieldbackground=SURFACE,foreground=TEXT,
                             font=("Segoe UI",10),rowheight=30,borderwidth=0,relief="flat")
        self.style.configure("Audit.Treeview.Heading",background="#222426",foreground=MUTED,
                             font=("Segoe UI",9,"bold"),relief="flat",padding=(8,8))
        self.style.map("Audit.Treeview",background=[("selected","#3A3D40")],foreground=[("selected",TEXT)])
        self.build()
        self.root.after(100,self.poll)

    def label(self,parent,text="",size=11,color=TEXT,bold=False,bg=PANEL,**kw):
        return tk.Label(parent,text=text,font=("Segoe UI",size,"bold" if bold else "normal"),fg=color,bg=bg,anchor="w",justify="left",**kw)
    def card(self,parent,padx=18,pady=14):
        f=tk.Frame(parent,bg=PANEL,highlightbackground=LINE,highlightthickness=1,padx=padx,pady=pady)
        return f
    def button(self,parent,text,command,kind="primary"):
        colors={"primary":("#E0E3E5","#202224"),"secondary":(BUTTON,TEXT),"ghost":(PANEL,MUTED)}
        b,fg=colors[kind]
        return tk.Button(parent,text=text,command=command,bg=b,fg=fg,activebackground=ACTIVE,activeforeground=TEXT,borderwidth=0,relief="flat",font=("Segoe UI",10,"bold"),padx=12,pady=7,cursor="hand2",disabledforeground="#686B70")

    def build(self):
        # Compact, neutral auditing utility: navigation and tabular evidence,
        # rather than promotional cards, gradients or large marketing headings.
        top=tk.Frame(self.root,bg=PANEL,padx=16,pady=7);top.pack(fill="x")
        self.label(top,"FuyaCheck",15,TEXT,True).pack(side="left",padx=(0,18))
        self.nav_buttons={}
        for key,title in [("matches","Sonuçlar"),("live","Aktif Oyun"),("coverage","Sistem"),("catalog",f"Veritabanı ({len(CATALOG)})")]:
            b=self.button(top,title,lambda key=key:self.show_view(key),"ghost")
            b.pack(side="left",padx=(0,3));self.nav_buttons[key]=b
        self.nav_buttons["matches"].configure(bg=ACTIVE,fg=TEXT)
        self.game_badge=self.label(top,"Minecraft durumu: bekleniyor",9,MUTED,True)
        self.game_badge.pack(side="right",padx=(6,0))
        self.label(top,VERSION,9,MUTED).pack(side="right")
        tk.Frame(self.root,bg=LINE,height=1).pack(fill="x")
        main=tk.Frame(self.root,bg=BG,padx=15,pady=10);main.pack(fill="both",expand=True)
        scanbox=self.card(main,padx=12,pady=9);scanbox.pack(fill="x",pady=(0,9))
        actions=tk.Frame(scanbox,bg=PANEL);actions.pack(fill="x")
        self.start_btn=self.button(actions,"Onayla ve taramayı başlat",self.start);self.start_btn.pack(side="left")
        self.cancel_btn=self.button(actions,"İptal",self.cancel,"secondary");self.cancel_btn.pack(side="left",padx=6);self.cancel_btn.configure(state="disabled")
        self.save_btn=self.button(actions,"Raporu kaydet",self.save,"secondary");self.save_btn.pack(side="left");self.save_btn.configure(state="disabled")
        self.pctlabel=self.label(actions,"0%",10,MUTED,True);self.pctlabel.pack(side="right")
        self.status_label=self.label(actions,size=10,color=MUTED);self.status_label.configure(textvariable=self.status);self.status_label.pack(side="right",padx=12)
        ttk.Progressbar(scanbox,style="Fuya.Horizontal.TProgressbar",variable=self.percent,maximum=100).pack(fill="x",pady=(8,5))
        self.label(scanbox,"Yerel tarama: Minecraft profilleri, JAR sınıfları, İndirilenler ve erişilebilir sabit diskler; açık Minecraft işlem göstergeleri.",9,MUTED,wraplength=1040).pack(anchor="w")
        self.label(scanbox,"Yalnızca kendi cihazında, gönüllü olarak başlat. Sistem, özel belge içerikleri ve diğer kullanıcılar atlanır. Veri gönderilmez; dosyalar değiştirilmez.",9,MUTED,wraplength=1040).pack(anchor="w",pady=(3,0))
        results=self.card(main,padx=12,pady=9);results.pack(fill="both",expand=True)
        topresult=tk.Frame(results,bg=PANEL);topresult.pack(fill="x")
        self.result_head=self.label(topresult,"Tarama bekleniyor",12,TEXT,True);self.result_head.pack(side="left",pady=(0,7))
        self.label(topresult,"297 isim/varyasyon • Doğrulanmış hash kataloğu: boş • Eşleşme kesin kanıt değildir.",9,MUTED).pack(side="right")
        cards=tk.Frame(results,bg=PANEL);cards.pack(fill="x",pady=(0,9))
        self.view_buttons={}
        self.view_labels={"matches":"Hile Eşleşmesi (bulgu)","modules":"Hile Modülleri (isim)","live":"Açık Hileler (isim)","coverage":"İncelenen JAR"}
        for i,(key,color) in enumerate([("matches",RED),("modules",AMBER),("live",BRIGHT),("coverage",GREEN)]):
            cards.grid_columnconfigure(i,weight=1,uniform="cards")
            b=tk.Button(cards,text=self.view_labels[key]+"   —",font=("Segoe UI",10,"bold"),
                        bg=SURFACE,fg=color,relief="flat",activebackground=ACTIVE,activeforeground=TEXT,
                        borderwidth=0,highlightbackground=LINE,highlightthickness=1,padx=6,pady=11,
                        command=lambda key=key:self.show_view(key),cursor="hand2",state="disabled")
            b.grid(row=0,column=i,sticky="nsew",padx=(0,5));self.view_buttons[key]=b
        nav=tk.Frame(results,bg=PANEL);nav.pack(fill="x",pady=(0,8))
        self.category_buttons={}
        for key in (None,*CATEGORIES):
            b=tk.Button(nav,text="Tümü" if key is None else CATEGORY_LABELS[key],font=("Segoe UI",9,"bold"),
                        bg=BUTTON,fg=TEXT,activebackground=ACTIVE,activeforeground=TEXT,relief="flat",
                        borderwidth=0,padx=8,pady=6,command=lambda key=key:self.select_category(key),state="disabled")
            b.pack(side="left",padx=(0,4));self.category_buttons[key]=b
        self.raw_button=self.button(nav,"JSON",lambda:self.show_view("raw"),"ghost")
        self.raw_button.pack(side="right");self.raw_button.configure(state="disabled")
        self.search_entry=tk.Entry(nav,textvariable=self.search,bg=SURFACE,fg=TEXT,insertbackground=TEXT,
                                   font=("Segoe UI",10),relief="flat",highlightbackground=LINE,highlightthickness=1,width=23)
        self.search_entry.pack(side="right",ipady=5,padx=(8,4))
        self.label(nav,"Ara:",9,MUTED).pack(side="right")
        self.row_count=self.label(results,"0 kayıt",9,MUTED);self.row_count.pack(anchor="w",pady=(0,4))
        self.table_area=tk.Frame(results,bg=PANEL);self.table_area.pack(fill="both",expand=True)
        self.tree=ttk.Treeview(self.table_area,show="headings",style="Audit.Treeview",selectmode="browse")
        yscroll=ttk.Scrollbar(self.table_area,orient="vertical",command=self.tree.yview)
        xscroll=ttk.Scrollbar(self.table_area,orient="horizontal",command=self.tree.xview)
        self.tree.configure(yscrollcommand=yscroll.set,xscrollcommand=xscroll.set)
        self.tree.grid(row=0,column=0,sticky="nsew");yscroll.grid(row=0,column=1,sticky="ns")
        xscroll.grid(row=1,column=0,sticky="ew")
        self.table_area.rowconfigure(0,weight=1);self.table_area.columnconfigure(0,weight=1)
        self.tree.tag_configure("odd",background="#202224")
        self.tree.tag_configure("even",background=SURFACE)
        self.tree.bind("<<TreeviewSelect>>",self.select_row)
        details=tk.Frame(results,bg=PANEL);details.pack(fill="x",pady=(8,0))
        self.preview=tk.Text(details,height=6,bg=SURFACE,fg=TEXT,font=("Segoe UI",10),relief="flat",wrap="word",padx=9,pady=6,highlightbackground=LINE,highlightthickness=1)
        sb=tk.Scrollbar(details,command=self.preview.yview);self.preview.configure(yscrollcommand=sb.set)
        sb.pack(side="right",fill="y");self.preview.pack(side="left",fill="both",expand=True)
        self.search.trace_add("write",lambda *_:self.populate_table())
        self.set_table(("Hile / Modül","Kategori","Seviye","Kaynak","Açıklama"),(170,130,170,130,420),[])
        self.set_preview("Tarama tamamlanınca sonuçlar tabloda görünür. Veritabanı sekmesi tarama yapmadan da kullanılabilir.")
        footer=tk.Frame(self.root,bg=BG,padx=16,pady=6);footer.pack(fill="x")
        self.label(footer,"Yerel ve gönüllü kontrol   |   Açık kaynak   |   Otomatik ban yok",9,MUTED,False,BG).pack(side="left")
        self.label(footer,"Raporlar yalnızca kullanıcı isterse kaydedilir. Açık oyun isimleri kullanım kanıtı değildir.",9,MUTED,False,BG).pack(side="right")

    def select_category(self,category):
        self.show_view("catalog" if self.current_view=="catalog" else "modules",category)

    def set_table(self,columns,widths,rows):
        self.table_rows=rows;self.table_columns=columns
        ids=tuple(f"c{i}" for i in range(len(columns)))
        self.tree.configure(columns=ids)
        for col,title,width in zip(ids,columns,widths):
            self.tree.heading(col,text=title)
            self.tree.column(col,width=width,minwidth=65,anchor="w",stretch=True)
        self.populate_table()

    def populate_table(self):
        if not hasattr(self,"tree"):return
        self.tree.delete(*self.tree.get_children())
        q=self.search.get().strip().casefold()
        self.detail_by_id={}
        shown=0
        for values,detail in self.table_rows:
            if q and q not in " ".join(str(x) for x in values).casefold():continue
            item=self.tree.insert("","end",values=values,tags=("even" if shown%2==0 else "odd",))
            self.detail_by_id[item]=detail;shown+=1
        self.row_count.configure(text=f"{shown} / {len(self.table_rows)} kayıt")

    def select_row(self,event=None):
        selection=self.tree.selection()
        if selection and selection[0] in self.detail_by_id:
            self.set_preview(self.detail_by_id[selection[0]])

    def catalog_rows(self,category):
        by_name={}
        for token,(name,group) in CATALOG.items():
            if category and group!=category:continue
            by_name.setdefault((name,group),[]).append(token)
        rows=[]
        for (name,group),tokens in sorted(by_name.items(),key=lambda pair:pair[0][0].casefold()):
            level="Bağlama bağlı" if any(t in AMBIGUOUS for t in tokens) else "İsim göstergesi"
            aliases=", ".join(sorted(tokens))
            desc="Bilinen istemci adı" if group=="Client" else f"{CATEGORY_LABELS.get(group,group)} modül adı"
            rows.append(((name,CATEGORY_LABELS.get(group,group),level,"Minecraft",aliases,desc),
                         f"{name} • {group}\n{aliases}\nBu bir isim/desen kategorisidir; doğrulanmış dosya imzası değildir."))
        return rows

    def render_table(self,key,category):
        if key=="catalog":
            self.set_table(("Hile adı","Kategori","Seviye","Bağlam","İsimler / desenler","Açıklama"),
                           (155,135,150,95,240,230),self.catalog_rows(category));return
        rows=[]
        if key=="matches":
            for digest,item in self.index["suspicious"]:
                jar=item["entry"];deep=jar.get("deep_scan",{})
                names=sorted({f["module"] for f in deep.get("findings",[])}|set(deep.get("client_name_indicators",[])))
                level="Doğrulanmış imza" if jar.get("verdict")=="known_cheat" else "Hile göstergesi"
                summary=", ".join(names or jar.get("signals",[]))
                rows.append(((digest[:12],"JAR",level,item["copies"],summary),f"SHA-256: {digest}\nKopyalar: {item['copies']}\nMod ID: {', '.join(jar.get('mod_ids',[]))}\n{summary}"))
            for name,count in sorted(self.index["filename"].items()):
                rows.append(((name,"Dosya adı","İsim göstergesi",count,"İçerik okunmadı"),f"{name}: {count} dosya adı eşleşmesi; içerik okunmadı."))
            self.set_table(("JAR / istemci","Tür","Seviye","Kopya","Göstergeler"),(160,95,165,65,470),rows)
        elif key=="modules":
            for group,items in self.index["modules"].items():
                if category and category!=group:continue
                for name,data in sorted(items.items(),key=lambda x:x[0].casefold()):
                    level="Bağlamsal gösterge" if any(h.get("confidence")!="identifier_only" for h in data["jars"].values()) else "İsim eşleşmesi"
                    evidence=[]
                    for digest,hit in sorted(data["jars"].items()):
                        evidence.append(f"{digest[:12]}: "+", ".join(f"{k}: {v}" for k,v in hit.get("evidence",{}).items()))
                    if data["filename_count"]:evidence.append(f"{data['filename_count']} dosya adı eşleşmesi")
                    rows.append(((name,CATEGORY_LABELS.get(group,group),level,len(data["jars"]),"; ".join(evidence)),
                                 f"{name} • {group}\n"+"\n".join(evidence)))
            self.set_table(("Hile modülü","Kategori","Seviye","JAR","Kanıt / kaynak"),(170,130,170,60,450),rows)
        elif key=="live":
            source_labels={"startup_agent":"JVM agent","startup_classpath":"JVM classpath","loaded_native_module":"Yüklenmiş yerel modül"}
            for hit in self.index["runtime"].get("named_indicators",[]):
                source=source_labels.get(hit["source"],hit["source"])
                rows.append(((hit["name"],source,"İsim göstergesi",hit["count"]),f"{hit['name']} • {source}\nEtkin hile modülü olduğunu tek başına kanıtlamaz."))
            self.set_table(("Hile / istemci","Çalışan oyun kaynağı","Seviye","Eşleşme"),(210,330,230,100),rows)
        else:
            self.set_table(("Bilgi","Değer"),(230,700),[((line.split(":",1)[0],line.split(":",1)[1].strip() if ":" in line else ""),line)
                           for line in coverage_lines(self.report) if ":" in line] if key=="coverage" else [])

    def set_preview(self,text):
        self.preview.configure(state="normal")
        self.preview.delete("1.0","end");self.preview.insert("1.0",text)
        for i,line in enumerate(text.splitlines(),1):
            if line.startswith("•"):self.preview.tag_add("finding",f"{i}.0",f"{i}.end")
            elif line and line==line.upper() and not line.startswith(" "):self.preview.tag_add("heading",f"{i}.0",f"{i}.end")
        self.preview.tag_configure("finding",foreground=AMBER)
        self.preview.tag_configure("heading",foreground=BLUE,font=("Segoe UI",10,"bold"))
        self.preview.configure(state="disabled");self.preview.yview_moveto(0)

    def start(self):
        if self.busy:return
        self.busy=True;self.report=None;self.index=None;self.cancelled.clear()
        self.start_btn.configure(state="disabled");self.cancel_btn.configure(state="normal");self.save_btn.configure(state="disabled")
        self.percent.set(0);self.pctlabel.configure(text="0%");self.result_head.configure(text="İnceleniyor…",fg=BLUE)
        for key,button in self.view_buttons.items():
            button.configure(text=self.view_labels[key]+"   —",state="disabled",bg=SURFACE)
        for key,button in self.category_buttons.items():
            button.configure(text="Tümü" if key is None else CATEGORY_LABELS[key],state="disabled")
        self.raw_button.configure(state="disabled")
        self.game_badge.configure(text="Minecraft durumu: kontrol ediliyor",fg=MUTED)
        self.set_table(("Hile / Modül","Kategori","Seviye","Kaynak","Açıklama"),(170,130,170,130,420),[])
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
            button.configure(text=f"{self.view_labels[key]}   {counts[key]}",state="normal")
        for key,b in self.category_buttons.items():
            title="Tümü" if key is None else CATEGORY_LABELS[key]
            count=self.index["module_count"] if key is None else len(self.index["modules"].get(key,{}))
            b.configure(text=f"{title} ({count})",state="normal")
        self.raw_button.configure(state="normal")
        match=r.get("process",{}).get("matched",0)
        self.game_badge.configure(text=f"Minecraft açık ({match})" if match else "Minecraft işlemi bulunamadı / erişilemedi",fg=GREEN if match else MUTED)
        self.status.set("Tamamlandı • Hiçbir veri gönderilmedi");self.percent.set(100);self.pctlabel.configure(text="100%")
        self.show_view("matches");self.save_btn.configure(state="normal")

    def show_view(self,key,category=None):
        if key!="catalog" and (not self.index or not self.report):
            self.current_view=key
            self.set_preview("Önce otomatik taramayı başlat. Veritabanı sekmesi tarama olmadan açılabilir.")
            return
        self.current_view=key;self.current_category=category
        for name,button in self.nav_buttons.items():
            active=(name==key or (name=="matches" and key in ("modules","raw")))
            button.configure(bg=ACTIVE if active else PANEL,fg=TEXT if active else MUTED)
        for name,button in self.view_buttons.items():
            button.configure(bg=ACTIVE if key==name else SURFACE)
        for name,button in self.category_buttons.items():
            if key=="catalog":
                count=len(self.catalog_rows(name))
                button.configure(text=f"{'Tümü' if name is None else CATEGORY_LABELS[name]} ({count})",state="normal")
            elif self.index:
                count=self.index["module_count"] if name is None else len(self.index["modules"].get(name,{}))
                button.configure(text=f"{'Tümü' if name is None else CATEGORY_LABELS[name]} ({count})",state="normal")
            button.configure(bg=ACTIVE if key in ("modules","catalog") and category==name else BUTTON)
        self.search.set("")
        self.render_table(key,category)
        if key=="catalog":
            lines=[f"Veritabanı: {len(CATALOG)} isim / varyasyon; {len(self.table_rows)} benzersiz gösterge.",
                   "İsim ve desenler statik tespit ipucudur. Doğrulanmış SHA-256 imzaları ayrıdır. Bir satır seçerek detayını görebilirsin."]
        elif key=="matches":lines=match_lines(self.index)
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
        app.nav_buttons["catalog"].invoke()
        assert len(app.tree.get_children())>200
        app.search.set("stashfinder")
        assert 0<len(app.tree.get_children())<10
        app.search.set("")
        app.nav_buttons["matches"].invoke()
        assert len(app.tree.get_children())==1
        root.after(150,root.destroy)
    root.mainloop()
