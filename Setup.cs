// Optional, per-folder bootstrap. The package list and SHA-256 values are
// compiled into the executable. No shell, admin rights, pip or PATH edits.
using System;
using System.IO;
using System.Reflection;
using System.IO.Compression;
using System.Net;
using System.Security.Cryptography;
using System.Diagnostics;
using System.Text;
using System.Linq;
[assembly:AssemblyTitle("Panorama360 Setup")]
[assembly:AssemblyVersion("1.2.1.0")]
class Setup {
    static readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string dest = Path.Combine(root,"engine");
    static readonly string cache = Path.Combine(root,"downloads");
    static readonly string work = Path.Combine(root,".setup-"+Guid.NewGuid().ToString("N"));
    static string Digest(string f) {
        using (var h=SHA256.Create())
        using (var s=File.OpenRead(f))
            return BitConverter.ToString(h.ComputeHash(s)).Replace("-","").ToLowerInvariant();
    }
    static string Obtain(Uri uri,string expected,bool offline) {
        if (uri.Scheme!="https") throw new InvalidDataException("HTTPS");
        string file=Path.Combine(cache,Path.GetFileName(uri.LocalPath));
        if (File.Exists(file) && Digest(file)==expected) return file;
        if (offline) throw new InvalidDataException("Нет файла с нужным SHA-256 в downloads. " + Path.GetFileName(file));
        if (File.Exists(file)) throw new InvalidDataException("Не совпал SHA-256. Уберите из downloads файл "+Path.GetFileName(file)+" и повторите.");
        string part=file+"."+Guid.NewGuid().ToString("N")+".part";
        try {
            var req=(HttpWebRequest)WebRequest.Create(uri);
            req.UserAgent="Panorama360/1.2.1";
            req.Timeout=60000;
            using (var r=(HttpWebResponse)req.GetResponse()) {
                if(r.ResponseUri.Scheme!="https") throw new InvalidDataException("HTTPS");
                using(var input=r.GetResponseStream())
                using(var output=new FileStream(part,FileMode.CreateNew,FileAccess.Write)){
                    byte[] buf=new byte[131072]; int n; long total=0, shown=-1;
                    while ((n=input.Read(buf,0,buf.Length))>0) {
                        total+=n;
                        if(total>220000000)throw new InvalidDataException("Размер файла превышает ожидаемый");
                        output.Write(buf,0,n);
                        if(total/1048576!=shown) {
                            shown=total/1048576;
                            Console.Write("\r  {0} МБ    ",shown);
                        }
                    }
                    Console.WriteLine();
                }
            }
            if (Digest(part)!=expected) throw new InvalidDataException("SHA-256 не совпал. Загрузка остановлена.");
            File.Move(part,file);
            return file;
        } finally { if(File.Exists(part)) File.Delete(part); }
    }
    static void Unpack(string id,string file) {
        string basePath=id=="python"||id=="ffmpeg" ? work : Path.Combine(work,"packages");
        using (var z=ZipFile.OpenRead(file)) {
            foreach (var e in z.Entries) {
                if(e.Name=="") continue;
                string name=e.FullName;
                if(id=="ffmpeg"){
                    if (name.EndsWith("/bin/ffmpeg.exe") || name.EndsWith("/bin/ffprobe.exe")) name=e.Name;
                    else if(name.EndsWith("/LICENSE")) name="FFmpeg-license.txt";
                    else continue;
                }
                string target=Path.GetFullPath(Path.Combine(basePath,name));
                if (!target.StartsWith(basePath+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase) || name.Contains(":"))
                    throw new InvalidDataException("Некорректный путь в архиве");
                Directory.CreateDirectory(Path.GetDirectoryName(target));
                e.ExtractToFile(target,false);
            }
        }
    }
    static void Verify(string name,string args) {
        var info=new ProcessStartInfo(Path.Combine(work,name),args){UseShellExecute=false,WorkingDirectory=work,RedirectStandardOutput=true};
        using(var p=Process.Start(info)){
            string data=p.StandardOutput.ReadToEnd();
            p.WaitForExit();
            if(p.ExitCode!=0 || String.IsNullOrWhiteSpace(data))throw new Exception("Ошибка проверки "+name);
        }
    }
    static void Run(bool gpu,bool offline) {
        if(Directory.Exists(dest)) throw new InvalidOperationException("Папка engine уже существует. Для новой установки распакуйте программу в отдельную папку.");
        if(root.Length>110) throw new InvalidOperationException("Выберите более короткий путь к программе.");
        ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
        Directory.CreateDirectory(cache);
        Directory.CreateDirectory(work);
        try {
            using(var s=Assembly.GetExecutingAssembly().GetManifestResourceStream("dependencies.txt"))
            using(var r=new StreamReader(s)){
                string line;
                while((line=r.ReadLine())!=null){
                    if(line.StartsWith("#")||line.Trim()=="")continue;
                    var cols=line.Split(' ');
                    if(cols[0]=="nvidia"&&!gpu)continue;
                    var uri=new Uri(cols[2]);
                    Console.WriteLine("{0}   {1}",Path.GetFileName(uri.LocalPath),uri.Host);
                    var file=Obtain(uri,cols[1],offline);
                    Unpack(cols[0],file);
                    Console.WriteLine("  SHA-256 OK");
                }
            }
            File.WriteAllText(Path.Combine(work,"python314._pth"),"python314.zip\n.\npackages\n..\\app\n",Encoding.ASCII);
            Console.WriteLine("Проверка компонентов…");
            Verify("python.exe","-B -c \"import numpy, scipy.signal, scipy.spatial.transform, soxr; print(numpy.__version__)\"");
            Verify("ffmpeg.exe","-version");
            Verify("ffprobe.exe","-version");
            Directory.Move(work,dest);
            Console.WriteLine("Готово. Запустите Panorama360.exe. Архивы из downloads можно перенести для автономной установки.");
        } finally {
            if (Directory.Exists(work) && String.Equals(Path.GetDirectoryName(work).TrimEnd('\\'),root.TrimEnd('\\'),StringComparison.OrdinalIgnoreCase)
                && Path.GetFileName(work).StartsWith(".setup-") && (File.GetAttributes(work)&FileAttributes.ReparsePoint)==0)
                Directory.Delete(work,true);
        }
    }
    static int Main(string[] args) {
        Console.OutputEncoding=Encoding.UTF8;
        bool interactive=args.Length==0;
        try {
            Console.WriteLine("Panorama360   /   Windows x64\n");
            bool gpu=args.Contains("--nvidia");
            if(interactive){
                Console.WriteLine("Компоненты будут загружены в папку программы с python.org, PyPI и gyan.dev.");
                Console.WriteLine("Источники и условия использования указаны в THIRD-PARTY.txt.\n");
                Console.WriteLine("  1    Процессор  ·  178 МБ");
                if(File.Exists(Path.Combine(root,@"app\sphere.ptx")))
                    Console.WriteLine("  2    Процессор и NVIDIA PyNvVideoCodec  ·  188 МБ");
                Console.WriteLine("  Enter    Выход\n");
                Console.Write("Выберите вариант и нажмите Enter   ");
                string c=Console.ReadLine();
                if (c!="1" && c!="2")return 0;
                gpu=c=="2";
            } else if(!args.Contains("--cpu")&&!gpu) throw new ArgumentException("Setup.exe --cpu | --nvidia [--offline]");
            if(gpu&&!File.Exists(Path.Combine(root,@"app\sphere.ptx")))throw new Exception("Сборка только для процессора.");
            Run(gpu,args.Contains("--offline"));
            return 0;
        } catch(Exception e){
            Console.Error.WriteLine("\n"+e.Message+"\nПроверьте доступ к источникам и свободное место. Можно вручную добавить файлы из dependencies.txt в downloads и повторить запуск.");
            return 1;
        } finally {
            if(interactive){Console.WriteLine("\nНажмите Enter, чтобы закрыть окно.");Console.ReadLine();}
        }
    }
}
