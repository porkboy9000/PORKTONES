using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Drawing;
using System.Diagnostics;
using System.Windows.Forms;
using System.Threading.Tasks;
using System.Collections.Generic;

[assembly: System.Reflection.AssemblyTitle("PORKTONES")]
[assembly: System.Reflection.AssemblyProduct("PORKTONES")]
[assembly: System.Reflection.AssemblyVersion("1.0.0.0")]
class Studio:Form {
    static string root=AppDomain.CurrentDomain.BaseDirectory;
    static string home=Directory.GetParent(root.TrimEnd('\\')).FullName;
    static string lib=Path.Combine(home,"NAM-Library");
    static string runs=Path.Combine(lib,"Runs");
    static string py=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),@"Programs\Python\Python313\python.exe");
    string project=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments),@"REAPER Media\AI test tone.rpp");
    string warm="",group="";
    bool busy=false;
    ListView tracks=new ListView();
    TextBox log=new TextBox();
    Label source,status;
    Button train,stop,checkpoint,browse,rescan,all;
    NumericUpDown steps,seed;
    Color bg=Color.FromArgb(22,27,35),panel=Color.FromArgb(34,42,54),mint=Color.FromArgb(107,231,190),muted=Color.FromArgb(176,191,210);
    T Place<T>(T c,int x,int y,int w,int h) where T:Control {
        c.SetBounds(x,y,w,h); Controls.Add(c);return c;
    }
    Label Note(string s,int x,int y,int w,int h,float size,bool bold=false){
        return Place(new Label{Text=s,ForeColor=bold?Color.White:muted,Font=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular),TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true},x,y,w,h);
    }
    Button Btn(string s,int x,int y,int w,Action f,bool primary=false){
        var b=Place(new Button{Text=s,BackColor=primary?mint:panel,ForeColor=primary?bg:Color.White,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand},x,y,w,34);
        b.FlatAppearance.BorderSize=0;b.Click+=(o,e)=>{try{f();}catch(Exception ex){MessageBox.Show(ex.Message);}};return b;
    }
    NumericUpDown Number(int x,int w,int min,int max,int v,int inc){
        return Place(new NumericUpDown{Minimum=min,Maximum=max,Value=v,Increment=inc,BackColor=panel,ForeColor=Color.White,BorderStyle=BorderStyle.FixedSingle,ThousandsSeparator=true},x,340,w,28);
    }
    static string Q(string s){return "\""+s+"\"";}
    static void Open(string path){Process.Start(new ProcessStartInfo(path){UseShellExecute=true});}
    void Say(string text){log.AppendText(text+Environment.NewLine);}
    Process Worker(string args){
        return new Process{StartInfo=new ProcessStartInfo(py,"-u engine.py "+args){WorkingDirectory=root,CreateNoWindow=true,UseShellExecute=false,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8}};
    }
    void Scan(){
        tracks.Items.Clear();source.Text=project;log.Clear();
        try{
            if(!File.Exists(project))throw new Exception("Select a saved REAPER project.");
            using(var p=Worker("scan "+Q(project))){
                p.Start();string output=p.StandardOutput.ReadToEnd();string errors=p.StandardError.ReadToEnd();p.WaitForExit();
                if(p.ExitCode!=0)throw new Exception(errors);
                foreach(string row in output.Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries)){
                    string[] a=row.TrimEnd('\r').Split('\t');
                    if(a.Length==5)tracks.Items.Add(new ListViewItem(a.Skip(1).ToArray()){Tag=a[0]});
                }
            }
            status.Text=tracks.Items.Count+" enabled ToneHub presets";
            if(warm!="")Say("Fine-tuning from "+warm);Say("Save your presets in REAPER, then rescan. Check one or more tracks.");
            Say("Only ToneHub is rendered. Your project and existing models stay unchanged.");
            if(tracks.Items.Count==0)Say("Enable a ToneHub VST3 insert and save the project.");
        }catch(Exception ex){status.Text="Could not read project";Say(ex.Message);}
    }
    void Shortcut(){
        string link=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"PORKTONES.lnk");
        if(File.Exists(link)){MessageBox.Show("A shortcut with this name already exists on your desktop.");return;}
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic s=shell.CreateShortcut(link);
        s.TargetPath=Application.ExecutablePath;s.WorkingDirectory=root;s.Description="Open PORKTONES";s.Save();
        Say("Desktop shortcut created.");
    }
    void ChooseProject(){
        using(var f=new OpenFileDialog{Filter="REAPER project|*.rpp",InitialDirectory=Path.GetDirectoryName(project)}){
            if(f.ShowDialog()==DialogResult.OK){project=f.FileName;Scan();}
        }
    }
    void ChooseCheckpoint(){
        if(warm!=""){warm="";checkpoint.Text="Load checkpoint";Say("New training from scratch.");return;}
        using(var f=new OpenFileDialog{Filter="Trusted PORKTONES checkpoints|*.pt",InitialDirectory=runs}){
            if(f.ShowDialog()==DialogResult.OK){warm=f.FileName;checkpoint.Text="Clear checkpoint";Say("Fine-tune from "+warm);}
        }
    }
    void LockControls(bool value){
        busy=value;stop.Enabled=value;
        foreach(Control c in new Control[]{tracks,browse,rescan,all,steps,seed,checkpoint,train})c.Enabled=!value;
    }
    async void Run(){
        var keys=tracks.CheckedItems.Cast<ListViewItem>().Select(i=>(string)i.Tag).ToArray();
        if(keys.Length==0){Say("Check a preset first.");return;}
        if(warm!=""&&keys.Length!=1){Say("Fine-tuning requires one checked preset.");return;}
        LockControls(true);log.Clear();
        try{
            group=Path.Combine(runs,DateTime.Now.ToString("yyyyMMdd-HHmmss")+"-"+Guid.NewGuid().ToString("N").Substring(0,5));
            Directory.CreateDirectory(group);
            string args="train "+Q(project)+" "+(int)steps.Value+" "+(int)seed.Value+" "+Q(group)+" "+Q(warm==""?"-":warm)+" "+string.Join(" ",keys);
            status.Text="Training "+keys.Length+" preset(s)";
            Say("Run "+Path.GetFileName(group));
            using(var p=Worker(args)){
                DataReceivedEventHandler line=(o,e)=>{if(e.Data!=null)BeginInvoke(new Action(()=>Say(e.Data)));};
                p.OutputDataReceived+=line;p.ErrorDataReceived+=line;p.Start();p.BeginOutputReadLine();p.BeginErrorReadLine();
                await Task.Run(()=>p.WaitForExit());
                status.Text=p.ExitCode==0?"Finished  /  See run files":p.ExitCode==2?"Stopped":"Error  /  Check run log";
                File.WriteAllText(Path.Combine(group,"training.log"),log.Text);
            }
        }catch(Exception ex){Say(ex.Message);status.Text="Run failed";}
        finally{LockControls(false);}
    }
    Studio(){
        Text="PORKTONES";
        Font=new Font("Segoe UI",10);ForeColor=Color.White;BackColor=bg;
        ClientSize=new Size(900,628);FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
        Directory.CreateDirectory(runs);
        Directory.CreateDirectory(Path.Combine(lib,"Current"));
        Note("PORKTONES",24,11,410,42,20,true);
        status=Note("Ready",540,16,336,32,10,true);status.TextAlign=ContentAlignment.MiddleRight;status.ForeColor=mint;
        source=Note("",24,58,590,34,10);
        browse=Btn("Open project",620,58,126,ChooseProject);
        rescan=Btn("Rescan",754,58,122,Scan);
        tracks.View=View.Details;tracks.FullRowSelect=true;tracks.CheckBoxes=true;tracks.BackColor=panel;tracks.ForeColor=Color.White;tracks.BorderStyle=BorderStyle.None;
        tracks.HeaderStyle=ColumnHeaderStyle.Nonclickable;
        tracks.Columns.Add("Track",205);tracks.Columns.Add("Artist",170);tracks.Columns.Add("ToneHub preset",252);tracks.Columns.Add("Amplifier",200);
        Place(tracks,24,106,852,189);
        all=Btn("All / none",24,334,107,()=>{bool v=tracks.CheckedItems.Count<tracks.Items.Count;foreach(ListViewItem item in tracks.Items)item.Checked=v;});
        Note("UPDATES",151,304,106,27,9);steps=Number(151,110,1000,200000,30000,5000);
        Note("SEED",280,304,88,27,9);seed=Number(280,84,0,999999,19,1);
        checkpoint=Btn("Load checkpoint",383,334,162,ChooseCheckpoint);
        stop=Btn("Stop",559,334,92,()=>{File.WriteAllText(Path.Combine(group,"stop"),"");Say("Stopping after the current render or training block...");stop.Enabled=false;});
        stop.Enabled=false;train=Btn("Train selected",664,334,212,Run,true);
        log.ReadOnly=true;log.Multiline=true;log.BackColor=Color.FromArgb(13,17,23);log.ForeColor=mint;log.Font=new Font("Consolas",10);log.ScrollBars=ScrollBars.Vertical;log.BorderStyle=BorderStyle.FixedSingle;
        Place(log,24,387,852,152);
        Btn("NAM library",24,556,143,()=>Open(Path.Combine(lib,"Current")));
        Btn("Run files",177,556,125,()=>Open(group==""?runs:group));
        Btn("Training log",312,556,140,()=>Process.Start("notepad.exe",Q(Path.Combine(lib,"NAM-Retraining-Log.md"))));
        Btn("Source folder",462,556,145,()=>Open(root));
        Btn("Guide",617,556,100,()=>Process.Start("notepad.exe",Q(Path.Combine(root,"Guide.txt"))));
        Btn("Desktop shortcut",727,556,149,Shortcut);
        Shown+=(o,e)=>Scan();
        FormClosing+=(o,e)=>{if(busy){e.Cancel=true;Say("Stop training before closing.");}};
    }
    [STAThread] static void Main(string[] args){
        Application.EnableVisualStyles();
        try{
            using(var w=new Studio()){
                if(args.Contains("--check")){
                    w.Scan();File.WriteAllText(Path.Combine(root,"check.txt"),w.status.Text+"\r\n"+w.log.Text);return;
                }
                Application.Run(w);
            }
        }catch(Exception ex){File.WriteAllText(Path.Combine(root,"startup-error.txt"),ex.ToString());MessageBox.Show(ex.Message);}
    }
}
