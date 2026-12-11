"""Inicia Compendium Studio desde la raíz de Noctari."""
import sys

if __name__=="__main__":
    if sys.argv[1:2]==["--verify"]:
        from CompendiumStudio.verify import main
        raise SystemExit(main(sys.argv[2:]))
    from CompendiumStudio.server import main
    main()
