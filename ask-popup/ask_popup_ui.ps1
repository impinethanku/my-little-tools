param([string]$SpecPath, [string]$OutPath)
# ask_popup.py가 부르는 창. spec(JSON)을 읽어 띄우고, 답을 OutPath에 JSON으로 쓴다.

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
Add-Type -ReferencedAssemblies System.Windows.Forms, System.Drawing @"
using System;
using System.Windows.Forms;
using System.Runtime.InteropServices;
public class QuietForm : Form {
  [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
  [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int i, int v);
  [DllImport("shell32.dll")] static extern void DragAcceptFiles(IntPtr h, bool a);
  [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern uint DragQueryFile(IntPtr d, uint i, System.Text.StringBuilder f, uint n);
  [DllImport("shell32.dll")] static extern void DragFinish(IntPtr d);
  [DllImport("user32.dll")] static extern bool ChangeWindowMessageFilterEx(IntPtr h, uint m, uint a, IntPtr p);
  public event EventHandler<DropArgs> FilesDropped;
  bool quiet = true;
  protected override void OnHandleCreated(EventArgs e) {
    base.OnHandleCreated(e);
    // 관리자 권한 창에도 일반 탐색기에서 끌어다 놓을 수 있게 WM_DROPFILES를 허용한다
    foreach (uint msg in new uint[] { 0x233, 0x4A, 0x49 }) { try { ChangeWindowMessageFilterEx(Handle, msg, 1, IntPtr.Zero); } catch {} }
    DragAcceptFiles(Handle, true);
  }
  protected override bool ShowWithoutActivation { get { return true; } }
  protected override CreateParams CreateParams {
    get { CreateParams p = base.CreateParams; p.ExStyle |= 0x8 | 0x40000 | 0x08000000; return p; }
  }
  protected override void WndProc(ref Message m) {
    if (m.Msg == 0x233) {
      uint n = DragQueryFile(m.WParam, 0xFFFFFFFF, null, 0);
      string[] files = new string[n];
      for (uint i = 0; i < n; i++) {
        var sb = new System.Text.StringBuilder(1024);
        DragQueryFile(m.WParam, i, sb, 1024);
        files[i] = sb.ToString();
      }
      DragFinish(m.WParam);
      if (FilesDropped != null) FilesDropped(this, new DropArgs { Files = files });
      return;
    }
    if (m.Msg == 0x21 && quiet) {
      quiet = false;
      SetWindowLong(Handle, -20, GetWindowLong(Handle, -20) & ~0x08000000);
      m.Result = new IntPtr(1);
      return;
    }
    base.WndProc(ref m);
  }
}
public class DropArgs : EventArgs { public string[] Files; }
public class W32 {
  [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr v);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern void keybd_event(byte k, byte s, uint f, UIntPtr e);
  [DllImport("user32.dll")] public static extern bool FlashWindow(IntPtr h, bool i);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
  [StructLayout(LayoutKind.Sequential)] struct LII { public uint cbSize; public uint dwTime; }
  [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LII p);
  public static double IdleSec() {
    LII l = new LII(); l.cbSize = (uint)Marshal.SizeOf(l);
    if (!GetLastInputInfo(ref l)) return 0;
    return unchecked((uint)Environment.TickCount - l.dwTime) / 1000.0;
  }
  public static void KeepTop(IntPtr h) { SetWindowPos(h, new IntPtr(-1), 0, 0, 0, 0, 0x0013); }
  [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
  [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int pid);
  // 사용자가 방금 이 창을 눌렀으므로 앞 창을 넘겨줄 수 있다. 최소화돼 있으면 복원한다.
  public static string RaiseApp(string name) {
    if (String.IsNullOrEmpty(name)) return "off";
    foreach (var p in System.Diagnostics.Process.GetProcessesByName(name)) {
      IntPtr h = p.MainWindowHandle;
      if (h == IntPtr.Zero) continue;
      if (IsIconic(h)) ShowWindow(h, 9);
      AllowSetForegroundWindow(p.Id);
      return SetForegroundWindow(h) ? "ok" : "denied";
    }
    return "no-window";
  }
}
"@
try { [void][W32]::SetProcessDpiAwarenessContext([IntPtr]::new(-4)) } catch { [void][W32]::SetProcessDPIAware() }

Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$LOG = Join-Path $env:TEMP "claude_ask_popup.log"
function Log($m) { try { Add-Content -Path $LOG -Encoding UTF8 -Value ("{0:HH:mm:ss} ui  {1}" -f (Get-Date), $m) } catch {} }
# 이벤트 처리 중 예외가 나도 '.NET Framework 처리되지 않은 예외' 창을 띄우지 않고 로그에만 남긴다
[System.Windows.Forms.Application]::SetUnhandledExceptionMode([System.Windows.Forms.UnhandledExceptionMode]::CatchException)
[System.Windows.Forms.Application]::add_ThreadException({ param($o, $ev) Log "unhandled: $($ev.Exception.Message)" })
[AppDomain]::CurrentDomain.add_UnhandledException({ param($o, $ev) Log "unhandled(domain): $($ev.ExceptionObject)" })
[System.Windows.Forms.Application]::EnableVisualStyles()

$spec = [IO.File]::ReadAllText($SpecPath, [Text.Encoding]::UTF8) | ConvertFrom-Json
$L = $spec.labels

$g = [System.Drawing.Graphics]::FromHwnd([IntPtr]::Zero)
$S = $g.DpiX / 96.0
$g.Dispose()
function px([double]$n) { [int]($n * $S) }

$BG  = [System.Drawing.Color]::FromArgb(30, 30, 30)
$FG  = [System.Drawing.Color]::FromArgb(242, 242, 242)
$SUB = [System.Drawing.Color]::FromArgb(154, 154, 154)
$ACC = [System.Drawing.Color]::FromArgb(255, 210, 63)
$BOXBG = [System.Drawing.Color]::FromArgb(43, 43, 43)
$FN  = "Malgun Gothic"
$fBody = New-Object System.Drawing.Font($FN, 10)
$fBold = New-Object System.Drawing.Font($FN, 11, [System.Drawing.FontStyle]::Bold)
$fHead = New-Object System.Drawing.Font($FN, 9, [System.Drawing.FontStyle]::Bold)
$fSmall = New-Object System.Drawing.Font($FN, 9)
$W = px 560

$form = New-Object QuietForm
$form.Text = $spec.title
$form.BackColor = $BG
$form.ForeColor = $FG
$form.Font = $fBody
$form.AutoScaleMode = [System.Windows.Forms.AutoScaleMode]::None
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedDialog
$form.MaximizeBox = $false
$form.MinimizeBox = $false
$form.ShowInTaskbar = -not $spec._test
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::Manual
$form.AutoSize = $true
$form.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
$form.KeyPreview = $true

$main = New-Object System.Windows.Forms.FlowLayoutPanel
$main.FlowDirection = [System.Windows.Forms.FlowDirection]::TopDown
$main.WrapContents = $false
$main.AutoSize = $true
$main.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
$main.Margin = New-Object System.Windows.Forms.Padding(0)
$main.Location = New-Object System.Drawing.Point(0, 0)

$outer = New-Object System.Windows.Forms.FlowLayoutPanel
$outer.FlowDirection = [System.Windows.Forms.FlowDirection]::TopDown
$outer.WrapContents = $false
$outer.AutoSize = $true
$outer.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
$outer.Padding = New-Object System.Windows.Forms.Padding((px 22), (px 18), (px 22), (px 16))
$form.Controls.Add($outer)

$scroll = New-Object System.Windows.Forms.Panel
$scroll.AutoScroll = $true
$scroll.Margin = New-Object System.Windows.Forms.Padding(0)
$scroll.Controls.Add($main)
$outer.Controls.Add($scroll)

function New-Label($text, $font, $color, $indent = 0, $top = 0) {
  $l = New-Object System.Windows.Forms.Label
  $l.Text = $text
  $l.Font = $font
  $l.ForeColor = $color
  $l.AutoSize = $true
  $l.MaximumSize = New-Object System.Drawing.Size(($W - $indent), 0)
  $l.Margin = New-Object System.Windows.Forms.Padding($indent, $top, 0, (px 2))
  $l
}
function New-Box($multi, $lines) {
  $t = New-Object System.Windows.Forms.TextBox
  $t.BackColor = $BOXBG
  $t.ForeColor = $FG
  $t.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
  $t.Font = $fBody
  $t.Width = $W
  $t.ImeMode = [System.Windows.Forms.ImeMode]::Hangul
  if ($multi) {
    $t.Multiline = $true
    $t.ScrollBars = [System.Windows.Forms.ScrollBars]::Vertical
    $t.Height = [int]($fBody.GetHeight() * $S * $lines + (px 10))
  }
  $t
}

$script:views = @()
function New-Html($page, $maxH, $bottom) {
  # 마크다운을 ask_popup.py(ask_md.py)가 HTML로 바꿔 넘기면 IE11 엔진 창에 그린다.
  $wb = New-Object System.Windows.Forms.WebBrowser
  $wb.Width = $W
  $wb.Height = px 24
  $wb.Margin = New-Object System.Windows.Forms.Padding(0, 0, 0, (px 2))
  $wb.ScriptErrorsSuppressed = $true
  $wb.AllowWebBrowserDrop = $false
  $wb.IsWebBrowserContextMenuEnabled = $false
  $wb.ScrollBarsEnabled = [bool]$maxH
  $wb.TabStop = $false
  $wb.Tag = @{ maxH = $maxH; bottom = $bottom; done = $false }
  $wb.Add_DocumentCompleted({
    param($wbx, $e)
    $t = $wbx.Tag
    if ($t.done) { return }
    $t.done = $true
    try {
      # 글자 크기는 New-Html에서 화면 배율을 곱해 넣었으므로 CSS px = 화면 px. 내용 높이에 맞춘다.
      $h = $wbx.Document.Body.Parent.ScrollRectangle.Height
      $b = $wbx.Document.Body.ScrollRectangle.Height
      if ($b -gt $h) { $h = $b }
      $h = [int][Math]::Ceiling($h) + 2
      if ($t.maxH -and $h -gt $t.maxH) { $h = $t.maxH }
      $wbx.Height = $h
      if ($t.bottom) { $wbx.Document.Window.ScrollTo(0, 1000000) }
      & $script:relayout
    } catch { Log "html size error: $_" }
  })
  $wb.Add_Navigating({ param($wbx, $e) try { if ($wbx.Tag.done) { $e.Cancel = $true } } catch { Log "navigating error: $_" } })
  # WebBrowser(IE)는 화면 배율을 따라가지 않는다. meta fs(배율 100% 기준 px)에 $S를 곱해 덮어쓴다.
  $fsm = [regex]::Match($page, '<meta name="fs" content="([\d.]+)">')
  $fs = 16.0
  if ($fsm.Success) { $fs = [double]::Parse($fsm.Groups[1].Value, [Globalization.CultureInfo]::InvariantCulture) }
  $fsTxt = ($fs * $S).ToString("0.#", [Globalization.CultureInfo]::InvariantCulture)
  $page = $page.Replace("</head>", "<style>body{font-size:${fsTxt}px}</style></head>")
  $wb.DocumentText = $page
  $script:views += $wb
  $wb
}

$script:atts = New-Object System.Collections.ArrayList
$ATTDIR = if ($spec.attach_dir) { [string]$spec.attach_dir } else { Join-Path $env:TEMP "claude_ask_attachments" }
$att = New-Object System.Windows.Forms.FlowLayoutPanel
$att.FlowDirection = [System.Windows.Forms.FlowDirection]::LeftToRight
$att.WrapContents = $true
$att.AutoSize = $true
$att.AutoSizeMode = [System.Windows.Forms.AutoSizeMode]::GrowAndShrink
$att.MaximumSize = New-Object System.Drawing.Size($W, 0)
$att.Margin = New-Object System.Windows.Forms.Padding(0, (px 8), 0, 0)
$att.Visible = $false
$IMGEXT = @(".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")
$tip = New-Object System.Windows.Forms.ToolTip

function Add-Thumb([string]$path) {
  $cell = New-Object System.Windows.Forms.Panel
  $cell.Size = New-Object System.Drawing.Size((px 72), (px 72))
  $cell.Margin = New-Object System.Windows.Forms.Padding(0, 0, (px 8), (px 4))
  $cell.BackColor = $BOXBG
  $pic = New-Object System.Windows.Forms.PictureBox
  $pic.Dock = [System.Windows.Forms.DockStyle]::Fill
  $pic.SizeMode = [System.Windows.Forms.PictureBoxSizeMode]::Zoom
  try {
    $fs = [IO.File]::OpenRead($path)
    try { $img = [System.Drawing.Image]::FromStream($fs); $pic.Image = New-Object System.Drawing.Bitmap($img); $img.Dispose() } finally { $fs.Dispose() }
  } catch { Log "thumb error: $_" }
  $x = New-Object System.Windows.Forms.Button
  $x.Text = "x"
  $x.Font = $fSmall
  $x.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
  $x.FlatAppearance.BorderSize = 0
  $x.BackColor = [System.Drawing.Color]::FromArgb(17, 17, 17)
  $x.ForeColor = $FG
  $x.Size = New-Object System.Drawing.Size((px 22), (px 22))
  $x.Location = New-Object System.Drawing.Point((px 50), 0)
  $x.TabStop = $false
  $x.Tag = @{ cell = $cell; path = $path }
  $x.Add_Click({
    param($b, $e)
    try {
      [void]$script:atts.Remove($b.Tag.path)
      $att.Controls.Remove($b.Tag.cell)
      $b.Tag.cell.Dispose()
      $att.Visible = $script:atts.Count -gt 0
      & $script:relayout
    } catch { Log "remove error: $_" }
  })
  $cell.Controls.Add($x)
  $cell.Controls.Add($pic)
  $x.BringToFront()
  $tip.SetToolTip($pic, $path)
  $att.Controls.Add($cell)
  [void]$script:atts.Add($path)
  $att.Visible = $true
  & $script:relayout
}
function New-AttPath([string]$ext) {
  [void](New-Item -ItemType Directory -Force -Path $ATTDIR)
  $base = Join-Path $ATTDIR ("{0:yyyyMMdd_HHmmss_fff}" -f (Get-Date))
  $p = "$base$ext"; $k = 1
  while (Test-Path $p) { $p = "${base}_$k$ext"; $k++ }
  $p
}
function Add-Files($files) {
  $n = 0
  if ($spec.editing) { return }
  foreach ($f in $files) {
    $ext = [IO.Path]::GetExtension($f).ToLower()
    if (-not ($IMGEXT -contains $ext) -or -not (Test-Path -LiteralPath $f -PathType Leaf)) { continue }
    try { $dst = New-AttPath $ext; Copy-Item -LiteralPath $f -Destination $dst; Add-Thumb $dst; $n++ } catch { Log "attach error: $_" }
  }
  $n
}
function Add-FromClipboard {
  if ($spec.editing) { return $false }
  # Ctrl+V: 클립보드 그림이나 복사한 그림 파일을 붙인다. 붙였으면 $true
  try {
    if ([System.Windows.Forms.Clipboard]::ContainsImage()) {
      $img = [System.Windows.Forms.Clipboard]::GetImage()
      $dst = New-AttPath ".png"
      $img.Save($dst, [System.Drawing.Imaging.ImageFormat]::Png); $img.Dispose()
      Add-Thumb $dst
      return $true
    }
    if ([System.Windows.Forms.Clipboard]::ContainsFileDropList()) {
      return ((Add-Files @([System.Windows.Forms.Clipboard]::GetFileDropList())) -gt 0)
    }
  } catch { Log "paste error: $_" }
  $false
}
function Att-Text {
  if ($script:atts.Count -eq 0) { return "" }
  ([string]$L.attachment + " ") + (@($script:atts) -join ", ")
}
$form.add_FilesDropped({ param($f, $ev) try { Log ("drop {0}" -f $ev.Files.Count); [void](Add-Files $ev.Files) } catch { Log "drop error: $_" } })

if ($spec.who) {
  $whoL = New-Label $spec.title (New-Object System.Drawing.Font($FN, 13, [System.Drawing.FontStyle]::Bold)) $ACC 0 0
  $whoL.Margin = New-Object System.Windows.Forms.Padding(0, 0, 0, (px 10))
  $main.Controls.Add($whoL)
}

$script:result = $null
$collect = $null
$firstInput = $null

if ($spec.mode -eq "questions") {
  $items = @()
  $i = 0
  foreach ($q in $spec.questions) {
    $grp = New-Object System.Windows.Forms.FlowLayoutPanel
    $grp.FlowDirection = [System.Windows.Forms.FlowDirection]::TopDown
    $grp.WrapContents = $false
    $grp.AutoSize = $true
    $grp.Margin = New-Object System.Windows.Forms.Padding(0, $(if ($i -gt 0) { px 16 } else { 0 }), 0, 0)
    if ($q.header) { $grp.Controls.Add((New-Label $q.header $fHead $ACC)) }
    if ($q._html) { $grp.Controls.Add((New-Html $q._html 0 $false)) }
    else { $grp.Controls.Add((New-Label $(if ($q._plain) { $q._plain } else { $q.question }) $fBold $FG 0 0)) }
    $opts = @()
    foreach ($o in $q.options) {
      if ($q.multiSelect) { $c = New-Object System.Windows.Forms.CheckBox } else { $c = New-Object System.Windows.Forms.RadioButton }
      $c.Text = $o.label
      $c.Font = $fBody
      $c.ForeColor = $FG
      $c.AutoSize = $true
      $c.Margin = New-Object System.Windows.Forms.Padding(0, (px 4), 0, 0)
      $grp.Controls.Add($c)
      $opts += $c
      if ($o.description) { $grp.Controls.Add((New-Label $(if ($o._plain) { $o._plain } else { $o.description }) $fSmall $SUB (px 20))) }
    }
    $grp.Controls.Add((New-Label $L.note $fSmall $SUB 0 (px 8)))
    $box = New-Box $false 1
    $grp.Controls.Add($box)
    if (-not $firstInput) { $firstInput = $box }
    $main.Controls.Add($grp)
    $items += ,@($q, $opts, $box)
    $i++
  }
  $collect = {
    $ans = [ordered]@{}
    foreach ($it in $items) {
      $q, $opts, $box = $it
      $typed = $box.Text.Trim()
      if ($q.multiSelect) {
        $a = @($opts | Where-Object { $_.Checked } | ForEach-Object { $_.Text }) -join ", "
        if ($typed) { $a = if ($a) { "$a ($($L.memo): $typed)" } else { $typed } }
      } else {
        $sel = $opts | Where-Object { $_.Checked } | Select-Object -First 1
        $a = if ($sel -and $typed) { "$($sel.Text) ($($L.memo): $typed)" } elseif ($sel) { $sel.Text } else { $typed }
      }
      if (-not $a -and $script:atts.Count -gt 0) { $a = $L.image }
      if (-not $a) { return $null }
      $ans[$q.question] = $a
    }
    if ($script:atts.Count -gt 0) {
      $k0 = @($ans.Keys)[0]
      $ans[$k0] = $ans[$k0] + " (" + (Att-Text) + ")"
    }
    @{ answers = $ans }
  }
} else {
  $waH = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea.Height
  if ($spec.html) {
    $show = New-Html $spec.html ([int]($waH * 0.5)) $true
  } else {
    $show = New-Box $true 14
    $show.ReadOnly = $true
    $show.BackColor = [System.Drawing.Color]::FromArgb(37, 37, 37)
    $show.Text = ($spec.text -replace "`r?`n", "`r`n")
    $form.Add_Shown({ try { $show.SelectionStart = $show.Text.Length; $show.ScrollToCaret() } catch { Log "shown error: $_" } })
  }
  $main.Controls.Add($show)
  $main.Controls.Add((New-Label $(if ($spec.editing) { $L.settings } else { $L.answer }) $fSmall $SUB 0 (px 10)))
  $box = New-Box $true $(if ($spec.editing) { 12 } else { 5 })
  if ($spec.editing) { $box.Text = $spec.initial -replace "`r?`n", "`r`n" }
  $main.Controls.Add($box)
  $firstInput = $box
  $collect = {
    $a = $box.Text.Trim()
    $t = Att-Text
    if ($t) { $a = if ($a) { "$a`r`n`r`n$t" } else { $t } }
    if ($a) { @{ answer = $a } } else { $null }
  }
}

$row = New-Object System.Windows.Forms.FlowLayoutPanel
$row.FlowDirection = [System.Windows.Forms.FlowDirection]::RightToLeft
$row.Width = $W
$row.AutoSize = $true
$row.Margin = New-Object System.Windows.Forms.Padding(0, (px 14), 0, 0)
function New-Btn($text, $back, $fore) {
  $b = New-Object System.Windows.Forms.Button
  $b.Text = $text
  $b.Font = $fBody
  $b.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
  $b.FlatAppearance.BorderSize = 0
  $b.BackColor = $back
  $b.ForeColor = $fore
  $b.AutoSize = $true
  $b.Padding = New-Object System.Windows.Forms.Padding((px 10), (px 3), (px 10), (px 3))
  $b
}
$send = New-Btn "$(if ($spec.editing) { $L.save } else { $L.send }) (Ctrl+Enter)" $ACC ([System.Drawing.Color]::FromArgb(17, 17, 17))
$skip = New-Btn $(if ($spec.editing) { $L.cancel } else { $L.skip }) ([System.Drawing.Color]::FromArgb(51, 51, 51)) $FG
$row.Controls.Add($send)
$row.Controls.Add($skip)
$outer.Controls.Add($att)
$outer.Controls.Add($row)

$doSend = {
  try {
    $r = & $collect
    if ($r) { $script:result = $r; $form.Close() } else { [System.Media.SystemSounds]::Beep.Play() }
  } catch { Log "send error: $_" }
}
$send.Add_Click($doSend)
$skip.Add_Click({
  try {
    $script:why = "skip-button"
    $script:result = @{ skip = $true }
    $form.Hide()
    Log ("raise app: {0}" -f [W32]::RaiseApp([string]$spec.focus_app))
    $form.Close()
  } catch { Log "skip error: $_"; try { $form.Close() } catch {} }
})
$form.Add_KeyDown({
  param($o, $k)
  try {
    if ($k.Control -and $k.KeyCode -eq [System.Windows.Forms.Keys]::Enter) { $k.SuppressKeyPress = $true; & $doSend }
    elseif ($k.Control -and $k.KeyCode -eq [System.Windows.Forms.Keys]::V) { if (Add-FromClipboard) { $k.SuppressKeyPress = $true; $k.Handled = $true } }
  } catch { Log "key error: $_" }
})

$script:relayout = {
  foreach ($v in $script:views) { if ($v.Parent) { $v.Parent.PerformLayout() } }
  $main.PerformLayout()
  $wa = [System.Windows.Forms.Screen]::PrimaryScreen.WorkingArea
  $pref = $main.PreferredSize
  $attH = 0
  if ($att.Visible) { $attH = $att.PreferredSize.Height + (px 8) }
  $maxH = [int]($wa.Height * 0.85) - $row.PreferredSize.Height - $attH - (px 80)
  if ($pref.Height -gt $maxH) {
    $scroll.Size = New-Object System.Drawing.Size(($pref.Width + [System.Windows.Forms.SystemInformation]::VerticalScrollBarWidth + (px 6)), $maxH)
  } else {
    $scroll.Size = $pref
  }
  $form.PerformLayout()
  if ($spec._test) { $form.Location = New-Object System.Drawing.Point(-20000, -20000) }   # 시험 창은 화면 밖
  else { $form.Location = New-Object System.Drawing.Point(($wa.Right - $form.Width - (px 16)), ($wa.Bottom - $form.Height - (px 16))) }
}
$form.Add_Load({ try { & $script:relayout } catch { Log "load error: $_" } })
if ($spec._test) {
  # 시험용(사람이 쓸 때는 spec에 _test가 없다): 포커스를 뺏지 않고 붙여넣기·보내기를 흉내 낸다
  $tt = New-Object System.Windows.Forms.Timer
  $tt.Interval = 1500
  $tt.Add_Tick({
    param($tm, $e)
    try {
      $tm.Stop()
      if ($spec._test.paste) { Log ("test paste={0}" -f (Add-FromClipboard)) }
      if ($spec._test.answer) { $box.Text = $spec._test.answer }
      if ($spec._test.pick) {
        foreach ($o in $items) {
          if ($spec._test.pickAll -and $o[0].multiSelect) {
            foreach ($option in $o[1]) { $option.Checked = $true }
          } elseif ($o[1].Count) { $o[1][0].Checked = $true }
        }
      }
      if ($spec._test.send) {
        $t2 = New-Object System.Windows.Forms.Timer
        $t2.Interval = [int]$spec._test.send
        $t2.Add_Tick({ param($tm2, $e2) try { $tm2.Stop(); & $doSend } catch { Log "test send error: $_" } })
        $t2.Start()
      }
    } catch { Log "test error: $_" }
  })
  $tt.Start()
}
$form.Add_Shown({
  try {
    if ($spec._test) { return }
    # 맨 위에 보이되 포커스는 뺏지 않는다(ShowWithoutActivation + WS_EX_NOACTIVATE). 작업 표시줄 깜빡임으로 알린다.
    [W32]::KeepTop($form.Handle)
    [void][W32]::FlashWindow($form.Handle, $true)
    if ($firstInput -and $spec.mode -ne "questions") { $form.ActiveControl = $firstInput }
  } catch { Log "shown error: $_" }
})

Log "shown mode=$($spec.mode)"
$script:why = ""
$form.Add_FormClosing({ param($o, $c) Log ("closing reason={0} why={1} sent={2}" -f $c.CloseReason, $script:why, [bool]$script:result) })
$away = New-Object System.Windows.Forms.Timer
$away.Interval = 2000
$away.Add_Tick({
  if ($spec.owner_event) {
    try {
      $owner = [Threading.EventWaitHandle]::OpenExisting([string]$spec.owner_event)
      $owner.Dispose()
    } catch [Threading.WaitHandleCannotBeOpenedException] {
      $script:why = "hook-exited"; $form.Close(); return
    }
  }
  try {
    if ($spec.away_sec -and [W32]::IdleSec() -gt [double]$spec.away_sec) {
      $script:why = "away"; $form.Close()
    }
  } catch { Log "away error: $_" }
})
$away.Start()
$end = New-Object System.Windows.Forms.Timer
$end.Interval = [int]$spec.wait_sec * 1000
$end.Add_Tick({ try { $script:why = "timeout"; $form.Close() } catch { Log "timeout error: $_" } })
$end.Start()

trap { Log "error: $_"; continue }
$form.Add_FormClosed({ try { [System.Windows.Forms.Application]::ExitThread() } catch { Log "closed error: $_" } })
$form.Show()
[System.Windows.Forms.Application]::Run()

if ($script:result) {
  [IO.File]::WriteAllText($OutPath, ($script:result | ConvertTo-Json -Depth 5 -Compress), (New-Object Text.UTF8Encoding($false)))
}
