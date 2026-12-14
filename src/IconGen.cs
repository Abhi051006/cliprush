using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;

class IconGen
{
    static void Main()
    {
        using (Bitmap bmp = new Bitmap(64, 64))
        {
            using (Graphics g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                using (SolidBrush bBg = new SolidBrush(Color.FromArgb(15, 18, 28)))
                    g.FillRectangle(bBg, 0, 0, 64, 64);
                using (SolidBrush bCirc = new SolidBrush(Color.FromArgb(99, 102, 241)))
                    g.FillEllipse(bCirc, 4, 4, 56, 56);
                using (SolidBrush bPlay = new SolidBrush(Color.FromArgb(251, 191, 36)))
                {
                    PointF[] pts = new PointF[] {
                        new PointF(24, 18),
                        new PointF(46, 32),
                        new PointF(24, 46)
                    };
                    g.FillPolygon(bPlay, pts);
                }
            }

            using (MemoryStream ms = new MemoryStream())
            {
                bmp.Save(ms, System.Drawing.Imaging.ImageFormat.Png);
                byte[] pngBytes = ms.ToArray();
                using (FileStream fs = File.Create("cliprush.ico"))
                using (BinaryWriter bw = new BinaryWriter(fs))
                {
                    bw.Write((short)0);
                    bw.Write((short)1);
                    bw.Write((short)1);
                    bw.Write((byte)64);
                    bw.Write((byte)64);
                    bw.Write((byte)0);
                    bw.Write((byte)0);
                    bw.Write((short)1);
                    bw.Write((short)32);
                    bw.Write((int)pngBytes.Length);
                    bw.Write((int)22);
                    bw.Write(pngBytes);
                }
            }
        }
    }
}
