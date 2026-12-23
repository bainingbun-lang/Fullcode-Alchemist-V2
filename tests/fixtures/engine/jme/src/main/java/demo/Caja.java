package demo;

import com.jme3.app.SimpleApplication;
import com.jme3.material.Material;
import com.jme3.math.ColorRGBA;
import com.jme3.scene.Geometry;
import com.jme3.scene.shape.Box;

public class Caja extends SimpleApplication {
    private Geometry box;

    @Override
    public void simpleInitApp() {
        box = new Geometry("box", new Box(1, 1, 1));
        Material material = new Material(assetManager, "Common/MatDefs/Misc/Unshaded.j3md");
        material.setColor("Color", ColorRGBA.Orange);
        box.setMaterial(material);
        rootNode.attachChild(box);
    }

    @Override
    public void simpleUpdate(float tpf) {
        box.rotate(tpf, tpf, 0);
    }
}
