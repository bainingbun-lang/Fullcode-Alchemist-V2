import pytest

from fca.engine import jme


def test_desktop_libraries_are_swapped():
    names = lambda *dep: [item[1] for item in jme.android_artifacts(*dep)]
    assert names("org.jmonkeyengine", "jme3-lwjgl3", "3.8.1") == ["jme3-android", "jme3-android-native"]
    assert names("com.github.stephengold", "Libbulletjme-Windows64", "22") == ["Libbulletjme-Android"]
    assert names("org.lwjgl", "lwjgl", "3") == []
    assert names("com.google.code.gson", "gson", "2") == ["gson"]


def test_pom_skips_test_dependencies_and_fills_properties(tmp_path):
    (tmp_path / "pom.xml").write_text(
        '<project xmlns="http://maven.apache.org/POM/4.0.0"><version>1</version><properties><v>3.8</v></properties>'
        "<dependencies><dependency><groupId>g</groupId><artifactId>a</artifactId><version>${v}</version></dependency>"
        "<dependency><groupId>g</groupId><artifactId>t</artifactId><version>1</version><scope>test</scope></dependency>"
        "</dependencies></project>")
    assert jme.read_pom(tmp_path / "pom.xml")[0] == [("g", "a", "3.8")]


def test_relative_paths_move_to_the_app_folder():
    assert jme.rewrite_paths('Path.of("o.json")') == 'Path.of(System.getProperty("fca.dir", "."), "o.json")'
    assert jme.rewrite_paths('Path.of("/tmp/o")') == 'Path.of("/tmp/o")'


def test_desktop_only_code_is_refused_unless_replaced(tmp_path):
    java = tmp_path / "game/src/main/java"
    java.mkdir(parents=True)
    (java / "Menu.java").write_text("import javax.swing.JFrame;\nclass Menu {}\n")
    with pytest.raises(ValueError, match="Menu.java"):
        jme.prepare(tmp_path / "game", tmp_path / "out", None)
    (tmp_path / "overlay").mkdir()
    (tmp_path / "overlay/remove.txt").write_text("java/Menu.java\n")
    jme.prepare(tmp_path / "game", tmp_path / "out", tmp_path / "overlay")
    assert (java / "Menu.java").is_file()


def test_jme_shader_is_made_valid_for_gles():
    resources = {"Common/MatDefs/Post/Downsample.frag": b"vec2(u - 2*x, v + 2*y)"}
    jme.fix_shaders(resources)
    assert resources["Common/MatDefs/Post/Downsample.frag"] == b"vec2(u - 2.0*x, v + 2.0*y)"


def test_only_a_game_with_its_own_menu_runs_in_a_second_process():
    assert ':game' not in jme.manifest("org.fca.a", "a", "A", "demo.App", None)
    assert ':game' in jme.manifest("org.fca.a", "a", "A", "", "demo.Menu")
