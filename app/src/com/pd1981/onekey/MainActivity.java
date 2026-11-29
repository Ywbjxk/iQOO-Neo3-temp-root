package com.pd1981.onekey;

import android.app.Activity;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.text.method.ScrollingMovementMethod;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;

import moe.shizuku.server.IRemoteProcess;
import moe.shizuku.server.IShizukuService;
import rikka.shizuku.Shizuku;

/**
 * PD1981 一键提权（手机端 App）
 *
 * 只有两个按钮：
 *   ① 申请 Shizuku 权限 —— 拿到 uid 2000（和 adb shell 同一身份）
 *   ② 提权              —— 调 /sdcard/PD1981/run.sh --modules
 *
 * 逻辑只有一份，还是在 run.sh 里；这个 App 只是遥控器。
 * 首次运行会把内置的包解到 /sdcard/PD1981。
 *
 * 两个"会重启"的地方，界面必须说清楚：
 *   · 抽卡没中 → 必须**手动重启手机**（run.sh 退出码 4）。日志末尾打醒目横幅。
 *   · 第⑤步挂载模块会**重启 zygote**（所有 App 都会被重启，本界面会闪退）。
 *     这属于正常，不是崩溃 —— 所以开始前就把它写进日志，重开 App 后会显示上次结果。
 */
public class MainActivity extends Activity {

    private static final int REQ_PERM = 1;
    private static final String ROOT = "/sdcard/PD1981";
    private static final String SH = ROOT + "/run.sh";
    /** run.sh 自己写的日志（每行 append，进程被杀也不会丢已写部分） */
    private static final String RUNLOG = "/data/local/tmp/PD1981/run.log";

    private final Handler ui = new Handler(Looper.getMainLooper());
    private TextView status;
    private String statusBase = "";
    private volatile String statusProbe = "";
    private TextView log;
    private Button bRoot;

    /** 输出里出现过"需要重启/未命中"的字样（退出码之外的第二道判据） */
    private volatile boolean sawRebootHint = false;

    /** 自动重启倒计时（没抽中时用）：true = 正在倒数，②按钮变成"取消" */
    private volatile boolean counting = false;
    private int countDown = 0;
    /** 自动重启的时间戳记录（防 bootloop：30 分钟内连做 3 次就停手） */
    private static final String AR_FILE = "/data/local/tmp/PD1981/autoreboot";
    private static final int AR_WINDOW_SEC = 1800;
    private static final int AR_MAX = 3;

    private final Shizuku.OnRequestPermissionResultListener permListener =
            (requestCode, grantResult) -> {
                if (requestCode == REQ_PERM) {
                    refreshStatus();
                    log("· Shizuku 授权结果：" + (grantResult == 0 ? "已允许" : "被拒绝") + "\n");
                }
            };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFF0B0F17);
        root.setPadding(dp(16), dp(16), dp(16), dp(10));

        TextView title = new TextView(this);
        title.setText("PD1981 一键提权");
        title.setTextColor(0xFFEDF3F9);
        title.setTextSize(20);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        root.addView(title);

        status = new TextView(this);
        status.setTextColor(0xFF9FB0C6);
        status.setTextSize(12);
        status.setPadding(0, dp(6), 0, dp(12));
        root.addView(status);

        // ── 只有这两个按钮 ──
        Button bPerm = btn("① 申请 Shizuku 权限", 0xFF2D333B, 15);
        bRoot = btn("② 提权", 0xFF1F6FEB, 18);
        root.addView(bPerm);
        root.addView(bRoot);

        log = new TextView(this);
        log.setTextColor(0xFFB9C7D6);
        log.setTextSize(11);
        log.setTypeface(Typeface.MONOSPACE);
        log.setMovementMethod(new ScrollingMovementMethod());
        log.setTextIsSelectable(true);

        ScrollView sc = new ScrollView(this);
        sc.setBackgroundColor(0xFF11161F);
        sc.setPadding(dp(10), dp(10), dp(10), dp(10));
        sc.addView(log, new ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        lp.topMargin = dp(10);
        root.addView(sc, lp);

        setContentView(root);

        bPerm.setOnClickListener(v -> { ensurePackage(); requestPermission(); });
        bRoot.setOnClickListener(v -> {
            if (counting) cancelAutoReboot();
            else startRoot();
        });

        Shizuku.addRequestPermissionResultListener(permListener);
        ensurePackage();
        // 上次跑到哪了（上一个 boot 或上一次点①之后，App 被 zygote 重启带走的情况）
        new Thread(this::showLastRun).start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        // 每次回到界面都重探一次：第⑤步会把本界面重启掉，回来时状态已经变了
        refreshStatus();
    }

    @Override
    protected void onDestroy() {
        Shizuku.removeRequestPermissionResultListener(permListener);
        super.onDestroy();
    }

    private Button btn(String text, int color, int sizeSp) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(sizeSp);
        b.setTypeface(Typeface.DEFAULT_BOLD);
        b.setBackgroundColor(color);
        b.setTextColor(0xFFFFFFFF);
        b.setPadding(dp(8), dp(14), dp(8), dp(14));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(10);
        b.setLayoutParams(lp);
        return b;
    }

    private int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density + 0.5f);
    }

    // ── 状态 ────────────────────────────────────────────────────────────
    private void refreshStatus() {
        boolean ping = false;
        try {
            ping = Shizuku.pingBinder();
        } catch (Throwable ignored) {
        }
        boolean granted = false;
        try {
            granted = ping && Shizuku.checkSelfPermission()
                    == android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (Throwable ignored) {
        }

        StringBuilder sb = new StringBuilder();
        sb.append(granted ? "Shizuku 已授权"
                : ping ? "Shizuku 运行中 · 未授权" : "Shizuku 未运行");
        sb.append("  ·  ").append(new File(SH).exists() ? "包已就位" : "包待解包");
        statusBase = sb.toString();
        paintStatus();

        // 顺手探一下系统真实状态（要有 Shizuku 或 root 才探得动）
        new Thread(() -> {
            String s = exec("u=$(id -u); "
                    + "o=$(grep -c 'overlay /system' /proc/1/mounts 2>/dev/null); "
                    + "c=$(ls /system/etc/security/cacerts 2>/dev/null | wc -l); "
                    + "s=$([ -e /system/bin/su ] && echo 有 || echo 无); "
                    + "echo uid=$u · overlay=$o · certs=$c · su=$s");
            if (s == null || s.trim().isEmpty()) return;
            String probe = s.trim().replace('\n', ' ');
            // uid=0 说明这次开机已经有 root，就不用再管 Shizuku 了
            if (probe.contains("uid=0")) probe += "   → 已有 root，可直接点②";
            statusProbe = probe;
            ui.post(this::paintStatus);
        }).start();
    }

    private void paintStatus() {
        status.setText(statusProbe.isEmpty() ? statusBase : statusBase + "\n" + statusProbe);
    }

    private void requestPermission() {
        try {
            if (!Shizuku.pingBinder()) {
                log("! Shizuku 没运行：先打开 Shizuku 启动服务\n"
                        + "  （已 root 可在 Shizuku 里选 root 启动，否则用无线调试启动）\n");
                return;
            }
            if (Shizuku.checkSelfPermission() == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                log("· Shizuku 权限已经授予过了\n");
                return;
            }
            if (Shizuku.isPreV11()) {
                log("! Shizuku 版本太旧，请升级\n");
                return;
            }
            Shizuku.requestPermission(REQ_PERM);
            log("· 已弹出授权请求，请在 Shizuku 弹窗里点「允许」\n");
        } catch (Throwable t) {
            log("! 申请权限失败: " + t + "\n");
        }
    }

    // ── 提权（唯一动作） ────────────────────────────────────────────────
    private void startRoot() {
        // 仅供调试（不真的跑 run.sh）：
        //   --ez fake_fail true     只走"没抽中"分支
        //   --ei fake_rc 141        模拟某个退出码（比如管道被打断的 141）
        boolean fakeFail = getIntent() != null && getIntent().getBooleanExtra("fake_fail", false);
        int forcedRc = getIntent() == null ? -999 : getIntent().getIntExtra("fake_rc", -999);
        if (fakeFail) forcedRc = 4;

        // /sdcard 的 FUSE 偶尔会 ENOTCONN（硬复位后 MediaProvider 没起来），
        // 这时退回 /data/local/tmp 里那份（run.sh 自己会维护这个副本）
        String script = SH;
        if (!new File(SH).canRead() && new File("/data/local/tmp/run.sh").exists()) {
            script = "/data/local/tmp/run.sh";
        }
        final String cmd = forcedRc != -999 ? "exit " + forcedRc
                : "sh " + script + " --modules --open-manager";
        sawRebootHint = false;
        log.setText("");
        if (forcedRc != -999) log("（调试：模拟退出码 " + forcedRc + "）\n");
        refreshStatus();
        bRoot.setEnabled(false);
        bRoot.setText("提权中…");

        new Thread(() -> {
            int rc = -1;
            String fail = null;
            try {
                Process p;
                if (shizukuGranted()) {
                    // Shizuku 13.x 的 Shizuku.newProcess 是 private，只能走 binder：
                    // getBinder() → IShizukuService.newProcess() → IRemoteProcess
                    IBinder b = Shizuku.getBinder();
                    IShizukuService svc = IShizukuService.Stub.asInterface(b);
                    IRemoteProcess rp = svc.newProcess(new String[]{"sh", "-c", cmd}, null, null);
                    pipe(fd(rp.getInputStream()));
                    pipe(fd(rp.getErrorStream()));
                    rc = rp.waitFor();
                } else {
                    try {
                        p = Runtime.getRuntime().exec(new String[]{"su", "-c", cmd});
                    } catch (IOException e) {
                        fail = "既没有 Shizuku 授权，也没有可用的 su。\n"
                                + "请先点「① 申请 Shizuku 权限」，允许后再点②。";
                        throw e;
                    }
                    ui.post(() -> log("(Shizuku 未授权，改用 su 执行)\n\n"));
                    pipe(p.getInputStream());
                    pipe(p.getErrorStream());
                    rc = p.waitFor();
                }
            } catch (Throwable t) {
                if (fail == null) fail = "执行失败：" + t;
            }

            final int frc = rc;
            final String fmsg = fail;
            ui.post(() -> {
                bRoot.setEnabled(true);
                bRoot.setText("② 提权");
                if (fmsg != null) {
                    banner("✗ " + fmsg);
                    refreshStatus();
                    return;
                }
                log("\n--- 退出码 " + frc + " ---\n");
                // 退出码不可全信（管道被打断会变成 141，脚本没走到 ④）。
                // 真判据只有一条：现在到底有没有 root。
                final int fRc = frc;
                new Thread(() -> {
                    Boolean root = fRc == -999 ? probeRoot() : Boolean.FALSE;
                    ui.post(() -> {
                        decide(fRc, root);
                        refreshStatus();
                    });
                }).start();
            });
        }).start();
    }

    /**
     * 跑完到底有没有 root。三态：
     *   TRUE  有（init_stage=5 或 id -u=0）
     *   FALSE 明确没有（探得到、但不是 root）
     *   null  探不到（挂载中途 su 会短暂消失）→ 重试 4 次，仍探不到按没中处理
     */
    /** 带超时的 exec：su 有时会卡住好几分钟（2026-11-28 21:32 就是这样误重启的） */
    private String execTimed(final String cmd, long ms) {
        final String[] out = new String[1];
        Thread t = new Thread(() -> out[0] = exec(cmd));
        t.setDaemon(true);
        t.start();
        try {
            t.join(ms);
        } catch (InterruptedException ignored) {
        }
        return t.isAlive() ? null : out[0];
    }

    private Boolean probeRoot() {
        for (int i = 0; i < 3; i++) {
            String st = execTimed("cat /sys/module/kernelsu/parameters/init_stage 2>/dev/null", 3500);
            if (st != null && st.trim().equals("5")) return Boolean.TRUE;
            String u = execTimed("id -u", 3500);
            if (u != null && "0".equals(u.trim())) return Boolean.TRUE;
            boolean blind = (st == null || st.trim().isEmpty())
                    && (u == null || u.trim().isEmpty());
            if (!blind) return Boolean.FALSE;
            try {
                Thread.sleep(2000);
            } catch (InterruptedException ignored) {
            }
        }
        return null;
    }

    private void decide(int rc, Boolean root) {
        if (Boolean.TRUE.equals(root)) {
            banner("✅ 已提权，正在打开管理器…");
            return;
        }
        if (rc == 2 || rc == 3) {
            banner("✗ 环境不符，已停止（原因见上）");
            return;
        }
        if (root == null) {
            // 探不到就**不重启**：以前这里当成"没中"，su 卡一下就把好机器重启了
            banner("? 查不到 root 状态（su 没响应）\n"
                    + "  不敢乱重启，先看一眼顶部状态；要重来就再点一次②。");
            return;
        }
        String why = rc == 4 ? "" : "，退出码 " + rc;
        banner("✗ 没中" + why + "，10 秒后自动重启（点②可取消）");
        beginAutoReboot();
    }

    // ── 没抽中 → 倒计时自动重启（②按钮在这期间变成"取消"） ─────────────
    private void beginAutoReboot() {
        int n = recentAutoReboots();
        if (n >= AR_MAX) {
            banner("⚠ 需要重启手机（已自动重启过 " + n + " 次，先停手）\n"
                    + "  30 分钟内连续没中，说明这次可能不是运气问题。\n"
                    + "  建议：看 /sdcard/PD1981/run.log，或换网络/开飞行模式再试，\n"
                    + "  也可以长按电源键手动重启。");
            return;
        }

        counting = true;
        countDown = 10;
        log("\n· 10 秒后自动重启（想取消就点下面那个按钮）\n");
        ui.post(tick);
    }

    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            if (!counting) return;
            if (countDown <= 0) {
                counting = false;
                doReboot();
                return;
            }
            bRoot.setText("取消自动重启（" + countDown + "s）");
            countDown--;
            ui.postDelayed(this, 1000);
        }
    };

    private void cancelAutoReboot() {
        counting = false;
        ui.removeCallbacks(tick);
        bRoot.setText("② 提权");
        log("· 已取消自动重启。需要时自己长按电源键重启。\n");
    }

    private void doReboot() {
        bRoot.setEnabled(false);
        bRoot.setText("正在重启…");
        log("\n· 正在重启手机…\n");
        new Thread(() -> {
            // 重启前最后确认一次：真有 root 就取消（宁可少重启，也不能把好机器重启了）
            if (Boolean.TRUE.equals(probeRoot())) {
                ui.post(() -> {
                    counting = false;
                    bRoot.setEnabled(true);
                    bRoot.setText("② 提权");
                    banner("· root 已经可用，取消重启");
                });
                return;
            }
            markAutoReboot();
            String r = null;
            try {
                // 此时没有 root，只能走 Shizuku 的 shell（uid 2000，有 REBOOT 权限）
                r = exec("svc power reboot 2>&1 || reboot 2>&1 || am start -a android.intent.action.REBOOT 2>&1");
            } catch (Throwable ignored) {
            }
            final String out = r;
            ui.post(() -> {
                bRoot.setEnabled(true);
                bRoot.setText("② 提权");
                banner("! 自动重启没成功" + (out == null || out.trim().isEmpty()
                        ? "" : "：" + out.trim()) + "\n  请长按电源键手动重启。");
            });
        }).start();
    }

    /** 30 分钟内自动重启过几次（防 bootloop） */
    private int recentAutoReboots() {
        String s = exec("cat " + AR_FILE + " 2>/dev/null");
        if (s == null || s.trim().isEmpty()) return 0;
        long now = System.currentTimeMillis() / 1000L;
        int n = 0;
        for (String line : s.split("\n")) {
            line = line.trim();
            if (line.isEmpty()) continue;
            try {
                if (now - Long.parseLong(line) <= AR_WINDOW_SEC) n++;
            } catch (NumberFormatException ignored) {
            }
        }
        return n;
    }

    private void markAutoReboot() {
        exec("mkdir -p /data/local/tmp/PD1981; date +%s >> " + AR_FILE);
    }

    private void banner(String s) {
        log("\n════════════════════════════\n");
        log(s + "\n");
        log("════════════════════════════\n");
    }

    // ── 上次跑到哪了 ────────────────────────────────────────────────────
    private void showLastRun() {
        String t = exec("tail -n 40 " + RUNLOG + " 2>/dev/null");
        if (t == null) return;
        t = t.trim();
        if (t.isEmpty()) return;
        // 已经收尾过的（"✅ 完成" 或 "需要重启"）就不刷屏了；
        // 只有"没走完"的情况才值得提示 —— 那就是被 zygote 重启带走了。
        boolean done = t.contains("✅ 完成") || t.contains("需要重启手机");
        if (done) return;

        final StringBuilder sb = new StringBuilder();
        sb.append("—— 上次运行（没走完，通常是第⑤步重启 zygote 时界面被带走，属正常）——\n");
        String[] lines = t.split("\n");
        int from = Math.max(0, lines.length - 12);
        for (int i = from; i < lines.length; i++) sb.append(lines[i]).append('\n');
        sb.append("—— 若上面停在⑤、且顶部 overlay=1 certs>100，就说明挂载已成功 ——\n\n");
        ui.post(() -> log.setText(sb.toString() + log.getText()));
    }

    // ── 执行帮助 ────────────────────────────────────────────────────────
    private InputStream fd(ParcelFileDescriptor pfd) {
        return new FileInputStream(pfd.getFileDescriptor());
    }

    private boolean shizukuGranted() {
        try {
            return Shizuku.pingBinder()
                    && Shizuku.checkSelfPermission() == android.content.pm.PackageManager.PERMISSION_GRANTED;
        } catch (Throwable t) {
            return false;
        }
    }

    /** 跑一条命令并收集输出（用于状态探测 / 读上次日志），失败返回 null */
    private String exec(String cmd) {
        StringBuilder sb = new StringBuilder();
        try {
            if (shizukuGranted()) {
                IBinder b = Shizuku.getBinder();
                IShizukuService svc = IShizukuService.Stub.asInterface(b);
                IRemoteProcess rp = svc.newProcess(new String[]{"sh", "-c", cmd}, null, null);
                drain(fd(rp.getInputStream()), sb);
                rp.waitFor();
            } else {
                Process p = Runtime.getRuntime().exec(new String[]{"su", "-c", cmd});
                drain(p.getInputStream(), sb);
                p.waitFor();
            }
            return sb.toString();
        } catch (Throwable t) {
            return null;
        }
    }

    private void drain(InputStream in, StringBuilder out) {
        try (BufferedReader r = new BufferedReader(new InputStreamReader(in))) {
            String line;
            while ((line = r.readLine()) != null) {
                out.append(line).append('\n');
                if (line.contains("重启手机") || line.contains("未命中")) sawRebootHint = true;
            }
        } catch (IOException ignored) {
        }
    }

    private void pipe(InputStream in) {
        new Thread(() -> {
            try (BufferedReader r = new BufferedReader(new InputStreamReader(in))) {
                String line;
                while ((line = r.readLine()) != null) {
                    final String s = line;
                    if (s.contains("重启手机") || s.contains("未命中")) sawRebootHint = true;
                    ui.post(() -> log(s + "\n"));
                }
            } catch (IOException ignored) {
                // 进程被 zygote 重启带走时会走到这里，属正常
            }
        }).start();
    }

    private void log(String s) {
        log.append(s);
        int off = log.getLayout() == null ? 0
                : log.getLayout().getLineTop(log.getLineCount()) - log.getHeight();
        if (off > 0) log.scrollTo(0, off);
    }

    // ── 内置包解压：/sdcard/PD1981 ──────────────────────────────────────
    // 不用 Java 直接写 /sdcard：Android 12 的分区存储下 App 写不进去
    // （实测 /sdcard/PD1981 是 root:everybody 770，untrusted_app 直接 EACCES）。
    // 改成交给 shell（Shizuku 的 uid 2000 / su）解包 —— 它本来就有 /sdcard 写权限，
    // 而且 chmod 也是它做，bin/ 下的可执行位不会丢。
    private void ensurePackage() {
        if (!needExtract()) {
            return;
        }
        new Thread(() -> {
            ui.post(() -> log("· 更新手机上的包（" + ROOT + "）…\n"));
            String apk = getPackageCodePath();
            String cmd = "set -e; T=/data/local/tmp/.pkgtmp; rm -rf $T; mkdir -p $T; cd $T; "
                    + "unzip -o '" + apk + "' 'assets/pkg/*' >/dev/null 2>&1; "
                    + "mkdir -p " + ROOT + "; cp -rf assets/pkg/* " + ROOT + "/; "
                    + "chmod 755 " + ROOT + "/run.sh " + ROOT + "/sh/*.sh " + ROOT + "/bin/* 2>/dev/null; "
                    + "cd /; rm -rf $T; echo PKG_OK";
            String out = exec(cmd);
            final boolean ok = out != null && out.contains("PKG_OK");
            if (ok) writeStamp();   // 记到自己私有目录，下次就不用再解
            final String txt = out == null ? "" : out.trim();
            ui.post(() -> {
                if (ok) {
                    log("· 包已就位\n");
                } else {
                    log("! 包没能解到手机（需要 Shizuku 或 root 才能写 " + ROOT + "）\n");
                    if (!txt.isEmpty()) log("   " + txt + "\n");
                }
                refreshStatus();
            });
        }).start();
    }

    /** 内置包版本和手机上已解的那份不一致（或没有）就要重解 */
    private boolean needExtract() {
        if (!new File(SH).exists()) return true;
        String a = assetStamp();
        String b = readText(stampFile());
        return a != null && !a.equals(b);
    }

    /** 指纹存在 App 自己的目录里 —— /sdcard/PD1981 是 root:everybody 770，App 读不到 */
    private File stampFile() {
        return new File(getFilesDir(), "pkgstamp");
    }

    private void writeStamp() {
        String a = assetStamp();
        if (a == null) return;
        try (FileOutputStream os = new FileOutputStream(stampFile())) {
            os.write(a.getBytes("UTF-8"));
        } catch (Throwable ignored) {
        }
    }

    private String assetStamp() {
        try (InputStream in = getAssets().open("pkg/pkgstamp.txt")) {
            return readAll(in);
        } catch (Throwable t) {
            return null;
        }
    }

    private String readText(File f) {
        if (!f.exists()) return null;
        try (InputStream in = new FileInputStream(f)) {
            return readAll(in);
        } catch (Throwable t) {
            return null;
        }
    }

    private String readAll(InputStream in) throws IOException {
        java.io.ByteArrayOutputStream bos = new java.io.ByteArrayOutputStream();
        byte[] buf = new byte[256];
        int n;
        while ((n = in.read(buf)) > 0) bos.write(buf, 0, n);
        return new String(bos.toByteArray(), "UTF-8").trim();
    }
}
