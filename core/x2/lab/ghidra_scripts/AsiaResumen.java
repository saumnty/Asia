// Script de Asia para Ghidra headless: SOLO LEE el programa ya analizado y escribe líneas «ASIA|clave|valor». No modifica nada,
// no abre red y no ejecuta el binario.
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.data.StringDataInstance;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.Program;
import ghidra.program.model.mem.MemoryBlock;
import ghidra.program.model.symbol.ExternalLocation;
import ghidra.program.model.symbol.ExternalLocationIterator;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

public class AsiaResumen extends GhidraScript {
    private String nonce = "";

    private String v(Object o) {
        return String.valueOf(o).replace("\r", " ").replace("\n", " ").replace("|", "/");
    }

    @Override
    public void println(String s) {
        super.println(nonce + s);
    }

    @Override
    public void run() throws Exception {
        String[] a = getScriptArgs();
        nonce = (a != null && a.length > 0) ? a[0] + "|" : "";
        Program p = currentProgram;
        println("ASIA|formato|" + p.getExecutableFormat());
        println("ASIA|lenguaje|" + p.getLanguageID());
        println("ASIA|compilador|" + p.getCompilerSpec().getCompilerSpecID());
        println("ASIA|base|" + p.getImageBase());
        println("ASIA|funciones|" + p.getFunctionManager().getFunctionCount());

        int bloques = 0;
        for (MemoryBlock b : p.getMemory().getBlocks()) {
            if (bloques++ >= 30) break;
            String perm = (b.isRead() ? "r" : "-") + (b.isWrite() ? "w" : "-") + (b.isExecute() ? "x" : "-");
            println("ASIA|bloque|" + v(b.getName()) + " " + perm + " " + b.getSize() + " bytes");
        }

        int n = 0;
        for (String lib : p.getExternalManager().getExternalLibraryNames()) {
            if (lib == null || lib.equals("<EXTERNAL>") || lib.equals("Unknown")) continue;
            ExternalLocationIterator it = p.getExternalManager().getExternalLocations(lib);
            int deLib = 0;
            while (it.hasNext() && n < 120 && deLib < 40) {
                ExternalLocation e = it.next();
                println("ASIA|import|" + v(lib) + "!" + v(e.getLabel()));
                n++;
                deLib++;
            }
        }

        List<Function> todas = new ArrayList<>();
        FunctionIterator fi = p.getFunctionManager().getFunctions(true);
        while (fi.hasNext()) {
            Function f = fi.next();
            if (!f.isExternal() && !f.isThunk()) todas.add(f);
        }
        todas.sort(Comparator.comparingLong((Function f) -> f.getBody().getNumAddresses()).reversed());
        for (int i = 0; i < Math.min(10, todas.size()); i++) {
            Function f = todas.get(i);
            println("ASIA|grande|" + v(f.getName()) + " en " + f.getEntryPoint() + " (" + f.getBody().getNumAddresses() + " bytes)");
        }

        int cadenas = 0;
        int mostradas = 0;
        for (Data d : p.getListing().getDefinedData(true)) {
            if (!d.hasStringValue()) continue;
            cadenas++;
            if (mostradas < 25) {
                StringDataInstance s = StringDataInstance.getStringDataInstance(d);
                String v = s.getStringValue();
                if (v != null && v.length() >= 6) {
                    println("ASIA|cadena|" + v(v.substring(0, Math.min(v.length(), 120))));
                    mostradas++;
                }
            }
        }
        println("ASIA|cadenas|" + cadenas);
        println("ASIA|fin|ok");
    }
}
