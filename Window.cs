using System;
using System.IO;
using System.Linq;
using System.Diagnostics;
using System.Text;
using System.Reflection;
using System.Globalization;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Web.Script.Serialization;
using D = System.Collections.Generic.Dictionary<string,object>;
using Forms = System.Windows.Forms;
[assembly:AssemblyTitle("Panorama360")]
[assembly:AssemblyVersion("1.2.1.0")]
class Panorama {
 static readonly string root = AppDomain.CurrentDomain.BaseDirectory;
 static string state = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Panorama360");
 static string prefs {get{return Path.Combine(state,"options.json");}}
 static readonly string[] backend = {"auto","gpu","cpu"}, repair = {"auto","filter","off"};
 static readonly string[] paths = {"Videos","Raw","Studio","Zoom","Output","At","Bitrate"}, toggles = {"Pan","Seam","Eq","Strict"};
 static readonly JavaScriptSerializer json = new JavaScriptSerializer();
 readonly Window w;
 bool active, scanning, requested, finished;
 string flag, lastFolder="", lastReport="", atlas="";
 int errors;
 T Part<T>(string name) where T:class { return (T)w.FindName(name); }
 Button B(string name){return Part<Button>(name);}
 TextBox T(string name){return Part<TextBox>(name);}
 TextBlock L(string name){return Part<TextBlock>(name);}
 CheckBox C(string name){return Part<CheckBox>(name);}
 ComboBox Combo(string name){return Part<ComboBox>(name);}
 ProgressBar Bar {get {return Part<ProgressBar>("Progress");}}
 static string Str(D d,string name){return d.ContainsKey(name)?Convert.ToString(d[name]):"";}
 static string Clean(string v){return v.Trim().Trim('"').Trim();}
 static string Quote(string s){return "\""+s+"\"";}
 void Write(string s){
  var box=T("Log");
  if(box.Text.Length>60000)box.Text=box.Text.Substring(box.Text.Length-40000);
  box.AppendText((box.Text.Length>0?"\r\n":"")+s);box.ScrollToEnd();
 }
 void Busy(bool on){
  active=on;
  foreach(string n in new[]{"Sources","Options","Start","Trial","Scan","OpenProject"})Part<FrameworkElement>(n).IsEnabled=!on;
  B("Pause").IsEnabled=on;B("Pause").Content="Пауза";
  if(!on)Bar.IsIndeterminate=false;
 }
 void Progress(double p){
  Bar.IsIndeterminate=false;Bar.Value=p;
  L("Percentage").Text=p.ToString("0.#")+" %";
 }
 void Browse(string n,string filter,bool multi=false){
  var dialog=new Microsoft.Win32.OpenFileDialog{Multiselect=multi,Filter=filter,CheckFileExists=true};
  if(dialog.ShowDialog(w)==true)T(n).Text=String.Join(Environment.NewLine,dialog.FileNames);
 }
 void Bind(string name,string field,string filter){
  var t=T(field);
  B(name+"Dir").Click+=delegate{
   using(var picker=new Forms.FolderBrowserDialog()){
    picker.ShowNewFolderButton=field=="Output";picker.Description=field=="Output"?"Выберите папку для результатов":"Выберите папку с исходниками";
    if(Directory.Exists(Clean(t.Text)))picker.SelectedPath=Clean(t.Text);
    if(picker.ShowDialog()==Forms.DialogResult.OK)t.Text=picker.SelectedPath;
   }
  };
  if(filter!=null)B(name+"File").Click+=delegate{Browse(field,filter,field=="Videos");};
  t.AllowDrop=true;
  t.PreviewDragOver+=(s,e)=>{if(e.Data.GetDataPresent(DataFormats.FileDrop)){e.Effects=DragDropEffects.Copy;e.Handled=true;}};
  t.PreviewDrop+=(s,e)=>{
   var files=e.Data.GetData(DataFormats.FileDrop) as string[];
   if(files==null || files.Length==0)return;
   e.Handled=true;
   if(field!="Videos" && files.Length>1){Write("Выберите один файл или перетащите папку целиком.");return;}
   t.Text=String.Join(Environment.NewLine,files);
  };
  t.TextChanged+=delegate{t.ToolTip=t.Text.Length==0?null:t.Text;};
 }
 void Open(string file){
  try{if(File.Exists(file)||Directory.Exists(file))Process.Start(new ProcessStartInfo(file){UseShellExecute=true});else Write("Файл ещё не создан или был перемещён.");}
  catch(Exception e){Write(e.Message);}
 }
 void Save(){
  try{
   Directory.CreateDirectory(state);
   var p=new D();
   foreach(string s in paths)p[s]=T(s).Text;
   foreach(string s in toggles)p[s]=C(s).IsChecked==true;
   foreach(string s in new[]{"Backend","Repair"})p[s]=Combo(s).SelectedIndex;
   File.WriteAllText(prefs,json.Serialize(p),Encoding.UTF8);
  }catch(Exception e){Write("Параметры не сохранены. "+e.Message);}
 }
 void Restore(){
  if(!File.Exists(prefs))return;
  try{
   var d=json.Deserialize<D>(File.ReadAllText(prefs,Encoding.UTF8));
   foreach(string s in paths)if(d.ContainsKey(s))T(s).Text=Str(d,s);
   foreach(string s in toggles)if(d.ContainsKey(s))C(s).IsChecked=Convert.ToBoolean(d[s]);
   foreach(string s in new[]{"Backend","Repair"})if(d.ContainsKey(s))Combo(s).SelectedIndex=Math.Max(0,Math.Min(2,Convert.ToInt32(d[s])));
   lastFolder=Clean(T("Output").Text);B("Folder").IsEnabled=Directory.Exists(lastFolder);
  }catch(Exception e){Write(e.Message);}
 }
 void OpenProject(string file){
  try{
   var d=json.Deserialize<D>(File.ReadAllText(file,Encoding.UTF8));
   var list=d["videos"] as System.Collections.IEnumerable;
   if(list==null || d["videos"] is String || String.IsNullOrEmpty(Str(d,"output")))throw new FormatException("Не распознан проект Panorama360.");
   var items=list.Cast<object>().Select(x=>Convert.ToString(x)).ToArray();
   if(items.Length==0)throw new FormatException("В проекте нет видео.");
   string tm=Convert.ToDouble(d["at"]).ToString("0.###",CultureInfo.InvariantCulture);
   int b=Array.IndexOf(backend,Str(d,"backend")),r=Array.IndexOf(repair,Str(d,"repair"));
   bool[] checks=toggles.Select(k=>Convert.ToBoolean(d[k.ToLowerInvariant()])).ToArray();
   if(b<0||r<0)throw new FormatException("Неизвестный режим обработки.");
   T("Videos").Text=String.Join(Environment.NewLine,items);
   foreach(string k in new[]{"Raw","Zoom","Studio","Output","Bitrate"})T(k).Text=Str(d,k.ToLowerInvariant());
   T("At").Text=tm;
   for(int i=0;i<checks.Length;i++)C(toggles[i]).IsChecked=checks[i];
   Combo("Backend").SelectedIndex=b;Combo("Repair").SelectedIndex=r;
   lastFolder=Clean(T("Output").Text);B("Folder").IsEnabled=Directory.Exists(lastFolder);B("Report").IsEnabled=false;
   L("Current").Text=Path.GetFileNameWithoutExtension(file);L("Status").Text="Проект открыт";Bar.Value=0;L("Percentage").Text="";
   T("Log").Text="Проверьте исходники или запустите пробу. Для папки будет обработана вся очередь.";
  }catch(Exception e){Write("Не удалось открыть проект. "+e.Message);}
 }
 void SaveProject(){
  try{
   var d=Config(false);d["at"]=Seconds(T("At").Text);
   var picker=new Microsoft.Win32.SaveFileDialog{Filter="Проект Panorama360|*.p360",DefaultExt=".p360",AddExtension=true,OverwritePrompt=true,FileName="Проект"};
   if(picker.ShowDialog(w)==true){
    if(!String.Equals(Path.GetExtension(picker.FileName),".p360",StringComparison.OrdinalIgnoreCase))throw new Exception("Выберите расширение .p360.");
    File.WriteAllText(picker.FileName,json.Serialize(d),Encoding.UTF8);Write("Сохранено — "+picker.FileName);
   }
  }catch(Exception e){Write(e.Message);}
 }
 static double Seconds(string v){
  string[] parts=v.Trim().Replace(',','.').Split(':');double t=0;
  if(parts.Length>3)throw new FormatException("Проверьте начало пробы.");
  for(int i=0;i<parts.Length;i++){
   double value;
   if(!Double.TryParse(parts[i],NumberStyles.AllowDecimalPoint,CultureInfo.InvariantCulture,out value) || value<0 || (i>0 && value>=60) || (i<parts.Length-1 && value%1!=0))
    throw new FormatException("Введите секунды, м:сс или ч:мм:сс.");
   t=t*60+value;
  }
  return t;
 }
 D Config(bool test){
  var d=new D();
  var videos=T("Videos").Text.Split(new[]{'\n','\r'},StringSplitOptions.RemoveEmptyEntries).Select(Clean).Where(x=>x.Length>0).ToArray();
  if(videos.Length==0)throw new Exception("Укажите панораму MP4 или папку с панорамами.");
  d["videos"]=videos;
  foreach(string k in new[]{"Raw","Zoom","Studio","Output"})d[k.ToLowerInvariant()]=Clean(T(k).Text);
  if(Str(d,"output")=="")throw new Exception("Выберите папку для результатов.");
  foreach(string k in toggles)d[k.ToLowerInvariant()]=C(k).IsChecked==true;
  if((bool)d["strict"]&&Str(d,"zoom")=="")throw new Exception("Укажите WAV или отключите пропуск роликов без пары.");
  d["backend"]=backend[Combo("Backend").SelectedIndex];d["repair"]=repair[Combo("Repair").SelectedIndex];
  d["test"]=test;d["at"]=test?Seconds(T("At").Text):0;
  int b;
  if(!Int32.TryParse(T("Bitrate").Text,out b)||b<15||b>240)throw new Exception("Допустимый битрейт от 15 до 240 Мбит/с.");
  d["bitrate"]=b;return d;
 }
 void Line(string line){
  if(String.IsNullOrWhiteSpace(line))return;
  if(!line.StartsWith("@360 ")){Write(line);return;}
  try{
   var d=json.Deserialize<D>(line.Substring(5));string msg=Str(d,"text");
   switch(Str(d,"kind")){
    case "item":
     L("Current").Text=Str(d,"number")+" / "+Str(d,"total")+"   "+Path.GetFileName(Str(d,"path"));
     Write("›  "+L("Current").Text);L("Status").Text="Чтение метаданных";Progress(0);Bar.IsIndeterminate=true;break;
    case "info":Write(Str(d,"desc"));if(!scanning){lastFolder=Str(d,"folder"); B("Folder").IsEnabled=true;}break;
    case "progress":
     if(!requested)L("Status").Text=msg;
     L("Status").ToolTip=msg;Progress(Convert.ToDouble(d["percent"]));break;
    case "warning":Write("⚠  "+msg);break;
    case "done":
     Progress(100);lastFolder=Str(d,"folder");lastReport=Path.Combine(lastFolder,"report.html");B("Report").IsEnabled=true;
     var s=d["summary"] as D;
     Write(msg+" · "+Str(s,"method")+" · WAV "+Str(s,"zoom")+" % · подмена "+Str(s,"swap")+" с");
     Write(lastFolder);break;
    case "atlas":atlas=Str(d,"path");B("Atlas").IsEnabled=true;break;
    case "finished":
     finished=true;errors=Convert.ToInt32(d["errors"]);
     L("Status").Text=errors==0?(scanning?"Проверка завершена":"Готово"):"Завершено с ошибками";
     if(errors==0)Progress(100);
     L("Current").Text="Всего роликов  "+Str(d,"total")+"     Успешно  "+(Convert.ToInt32(d["total"])-errors)+"     Ошибок  "+errors;break;
    case "error":Write("Ошибка. "+msg);L("Status").Text="Проверьте журнал";errors++;break;
    case "paused":L("Status").Text="Пауза";Write("Для продолжения повторите запуск с теми же настройками.");break;
   }
  }catch(Exception e){Write(e.Message);}
 }
 void Dispatch(Action a){w.Dispatcher.BeginInvoke(a);}
 void Start(bool test,bool scan){
  if(active)return;
  if(!File.Exists(Path.Combine(root,@"engine\python.exe"))){
   MessageBox.Show(w,"Для обработки один раз запустите Setup.exe из папки программы. Плеер доступен сразу.","Panorama360");
   return;
  }
  try{
   D cfg=Config(test);
   Save();
   string id=Guid.NewGuid().ToString("N");flag=Path.Combine(state,id+".pause");
   string path=Path.Combine(state,id+".json");
   File.WriteAllText(path,json.Serialize(cfg),Encoding.UTF8);
   var info=new ProcessStartInfo(Path.Combine(root,@"engine\python.exe"),"-B -u "+Quote(Path.Combine(root,@"app\main.py"))+" --config "+Quote(path)+" --pause "+Quote(flag)+(scan?" --scan":"")){
    UseShellExecute=false,CreateNoWindow=true,WorkingDirectory=root,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
   };
   info.EnvironmentVariables.Remove("P360_JOB");info.EnvironmentVariables.Remove("P360_PAUSE");
   var proc=new Process{StartInfo=info};
   DataReceivedEventHandler read=(s,e)=>{if(e.Data!=null)Dispatch(()=>Line(e.Data));};
   proc.OutputDataReceived+=read;proc.ErrorDataReceived+=read;
   T("Log").Clear();requested=false;finished=false;scanning=scan;errors=0;
   Busy(true);B("Report").IsEnabled=false;B("Folder").IsEnabled=false;
   L("Mode").Text=scan?"Проверка исходников":test?"Пробный экспорт":"Полный экспорт";
   L("Current").Text="Поиск исходников и проектов Studio";L("Status").Text="Подготовка";L("Percentage").Text="";Bar.IsIndeterminate=true;
   proc.Start();proc.BeginOutputReadLine();proc.BeginErrorReadLine();
   System.Threading.Tasks.Task.Run(delegate{
    int code=-1;string problem="";
    try{proc.WaitForExit();code=proc.ExitCode;}
    catch(Exception e){problem=e.Message;}
    finally{proc.Dispose();try{File.Delete(path);File.Delete(flag);}catch{}}
    Dispatch(delegate{
     Busy(false);
     if(problem.Length>0)Write(problem);
     if(code==3)L("Status").Text="Пауза";
     else if(!finished){L("Status").Text="Работа остановлена";if(errors==0)Write("Код завершения "+code+". Проверьте process.log.");}
     L("Mode").Text="Локальная обработка";
    });
   });
  }catch(Exception e){Busy(false);L("Status").Text="Проверьте настройки";Write(e.Message);}
 }
 Panorama(bool qa){
  using(var xml=Assembly.GetExecutingAssembly().GetManifestResourceStream("Window.xaml"))w=(Window)XamlReader.Load(xml);
  Bind("Video","Videos","Панорама|*.mp4");Bind("Raw","Raw","Камера Insta360|*.insv");Bind("Zoom","Zoom","Рекордер|*.wav");Bind("Studio","Studio","Проект Studio|*.insprj;*.json");Bind("Out","Output",null);
  B("Scan").Click+=delegate{Start(false,true);};B("Trial").Click+=delegate{Start(true,false);};B("Start").Click+=delegate{Start(false,false);};
  B("Pause").Click+=delegate{
   try{File.WriteAllText(flag,"pause");requested=true;B("Pause").IsEnabled=false;L("Status").Text="Завершаю текущую операцию";}
   catch(Exception e){Write(e.Message);}
  };
  B("Report").Click+=delegate{Open(lastReport);};
  B("Atlas").Click+=delegate{Open(atlas);};
  T("Output").TextChanged+=delegate{
   try{atlas=Path.Combine(Clean(T("Output").Text),"Atlas360.html");B("Atlas").IsEnabled=File.Exists(atlas);}
   catch(ArgumentException){B("Atlas").IsEnabled=false;}
  };
  B("Folder").Click+=delegate{Open(Directory.Exists(lastFolder)?lastFolder:Clean(T("Output").Text));};
  B("Help").Click+=delegate{Open(Path.Combine(root,"guide.html"));};
  B("Spatial").Click+=delegate{Open(Path.Combine(root,"AmbiX.html"));};
  B("SaveProject").Click+=delegate{SaveProject();};
  B("OpenProject").Click+=delegate{
   var picker=new Microsoft.Win32.OpenFileDialog{Filter="Проект Panorama360|*.p360",CheckFileExists=true};
   string dir=Path.Combine(root,"Проекты");
   if(Directory.Exists(dir))picker.InitialDirectory=dir;
   if(picker.ShowDialog(w)==true)OpenProject(picker.FileName);
  };
  if(!qa){
   w.Width=Math.Min(w.Width,SystemParameters.WorkArea.Width-12);w.Height=Math.Min(w.Height,SystemParameters.WorkArea.Height-12);
   Restore();
   w.Closing+=(s,e)=>{if(active){e.Cancel=true;Write("Дождитесь окончания обработки или нажмите «Пауза», затем закройте окно.");}else Save();};
  }
 }
 void Test(string png){
  if(Seconds("1:12:34,5")!=4354.5)throw new Exception("Time format");
  string sample=Path.Combine(Path.GetDirectoryName(Path.GetFullPath(png)),"Камера.mp4");
  if(File.Exists(sample)){
   state=Path.Combine(Path.GetDirectoryName(sample),"ui-check");
   Directory.CreateDirectory(state);
   T("Videos").Text=sample;T("Output").Text=Path.Combine(state,"output");T("At").Text="0:02,25";
   string demo=Path.Combine(state,"roundtrip.p360");
   File.WriteAllText(demo,json.Serialize(Config(true)),Encoding.UTF8);
   T("Videos").Clear();T("At").Clear();OpenProject(demo);
   if(T("Videos").Text!=sample || Seconds(T("At").Text)!=2.25)throw new Exception("Project round trip");
   T("At").Text="0:00";
   Start(false,true);
   var timer=new System.Windows.Threading.DispatcherTimer{Interval=TimeSpan.FromMilliseconds(80)};
   var frame=new System.Windows.Threading.DispatcherFrame();
   DateTime start=DateTime.UtcNow;
   timer.Tick+=delegate{if(!active||(DateTime.UtcNow-start).TotalMinutes>4)frame.Continue=false;};
   timer.Start();System.Windows.Threading.Dispatcher.PushFrame(frame);timer.Stop();
   var msg=L("Status").Text+"\r\n"+T("Log").Text;
   if(!finished || errors>0 || !msg.Contains("1024 × 512"))throw new Exception(msg);
   File.WriteAllText(Path.Combine(state,"verified.txt"),msg+"\r\n.p360 OK",Encoding.UTF8);
   T("Videos").Clear();T("Output").Clear();L("Status").Text="Ожидание";
   L("Current").Text="Добавьте панораму, чтобы начать";Bar.Value=0;L("Percentage").Text="";
   T("Log").Text="Проверка покажет разрешение, число исходников и ключей Studio. Поиск пары по звуку начнётся при экспорте.";
  }
  var main=(FrameworkElement)w.Content;
  w.Content=null;
  var host=new Border{Child=main,Background=w.Background,Resources=w.Resources};
  TextElementFont(host);
  Size size=new Size(1104,766);host.Measure(size);host.Arrange(new Rect(size));host.UpdateLayout();
  var bitmap=new RenderTargetBitmap(1104,766,96,96,PixelFormats.Pbgra32);
  bitmap.Render(host);
  var enc=new PngBitmapEncoder();enc.Frames.Add(BitmapFrame.Create(bitmap));
  using(var stream=File.Create(png))enc.Save(stream);
 }
 void TextElementFont(Border b){
  System.Windows.Documents.TextElement.SetFontFamily(b,w.FontFamily);
  System.Windows.Documents.TextElement.SetFontSize(b,w.FontSize);
  System.Windows.Documents.TextElement.SetForeground(b,w.Foreground);
 }
 [STAThread] static int Main(string[] args){
  bool test=args.Length==2&&args[0]=="--selftest";
  try{
   var a=new Application();
   var app=new Panorama(test);
   if(test){app.Test(args[1]);return 0;}
   if(args.Length==1 && String.Equals(Path.GetExtension(args[0]),".p360",StringComparison.OrdinalIgnoreCase))app.OpenProject(args[0]);
   return a.Run(app.w);
  }catch(Exception e){
   if(test)File.WriteAllText(args[1]+".log",e.ToString());
   else MessageBox.Show(e.Message,"Panorama360",MessageBoxButton.OK,MessageBoxImage.Error);
   return 1;
  }
 }
}
