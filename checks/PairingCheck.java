import javax.imageio.ImageIO;
import java.io.File;
import java.awt.image.BufferedImage;
import java.nio.file.Files;
import java.nio.file.Paths;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

/** Validate the APK's luminance decoding path using test QR images from the Windows packager. */
public class PairingCheck {
    public static void main(String[] paths) throws Exception {
        int passed=0;
        for(String path:paths) {
            BufferedImage image=ImageIO.read(new File(path));
            int n=image.getWidth();
            if(n!=image.getHeight()) throw new AssertionError("Expected square QR");
            String expected=Files.readString(Paths.get(path+".txt"));
            byte[] gray=new byte[n*n];
            for(int y=0;y<n;y++)for(int x=0;x<n;x++)
                gray[y*n+x]=(byte)(image.getRGB(x,y)&255);
            for(int a=0;a<4;a++){
                PlanarYUVLuminanceSource source=new PlanarYUVLuminanceSource(gray,n,n,0,0,n,n,false);
                String text=new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(source))).getText();
                if(!expected.equals(text)) throw new AssertionError("Pairing contents changed");
                passed++;
                byte[] rotated=new byte[gray.length];
                for(int y=0;y<n;y++)for(int x=0;x<n;x++) rotated[(n-1-x)*n+y]=gray[y*n+x];
                gray=rotated;
            }
        }
        if(passed<4) throw new AssertionError("No input images");
        System.out.println(passed+" QR decodes passed with ZXing and the Android Y-plane code path.");
    }
}
