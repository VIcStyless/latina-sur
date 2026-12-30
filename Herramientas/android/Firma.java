import com.android.apksig.ApkSigner;
import com.android.apksig.ApkVerifier;
import java.io.File;
import java.io.FileInputStream;
import java.nio.file.Files;
import java.security.KeyStore;
import java.security.PrivateKey;
import java.security.cert.X509Certificate;
import java.util.List;

/** Firma el APK y comprueba la firma. Uso: Firma entrada.apk salida.apk almacen.p12 fichero_de_la_contrasena */
public final class Firma {
  public static void main(String[] a) throws Exception {
    char[] c = new String(Files.readAllBytes(new File(a[3]).toPath()), "UTF-8").trim().toCharArray();
    KeyStore k = KeyStore.getInstance("PKCS12");
    try (FileInputStream f = new FileInputStream(a[2])) { k.load(f, c); }
    PrivateKey p = (PrivateKey) k.getKey("latinasur", c);
    X509Certificate x = (X509Certificate) k.getCertificate("latinasur");
    ApkSigner.SignerConfig s = new ApkSigner.SignerConfig.Builder("latinasur", p, List.of(x)).build();
    new ApkSigner.Builder(List.of(s)).setInputApk(new File(a[0])).setOutputApk(new File(a[1])).setV1SigningEnabled(false).setV2SigningEnabled(true).setV3SigningEnabled(true).build().sign();
    ApkVerifier.Result r = new ApkVerifier.Builder(new File(a[1])).build().verify();
    System.out.println("firma correcta: " + r.isVerified() + " (v2 " + r.isVerifiedUsingV2Scheme() + ", v3 " + r.isVerifiedUsingV3Scheme() + "), avisos " + r.getWarnings().size());
    for (Object e : r.getErrors()) System.out.println("  error: " + e);
    if (!r.isVerified()) System.exit(1);
  }
}
