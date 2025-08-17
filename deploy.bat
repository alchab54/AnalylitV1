@echo off
REM AnalyLit V1.3.1 - Script de Déploiement Windows avec Menu Interactif
REM Plateforme d'Analyse IA de Littérature Scientifique

setlocal

REM --- Configuration ---
SET "PROJECT_NAME=analylit"
SET "VERSION=1.3.1"

REM --- Logique principale ---
IF "%~1"=="" GOTO :main_menu
GOTO :run_command

:run_command
    SET "COMMAND=%~1"
    SET "ARG=%~2"
    CALL :%COMMAND% %ARG%
    GOTO :eof

:main_menu
    cls
    ECHO.
    ECHO ==================================================
    ECHO     AnalyLit V%VERSION% - Menu Principal
    ECHO ==================================================
    ECHO.
    ECHO   1. Installer l'application (premiere utilisation)
    ECHO   2. Demarrer les services
    ECHO   3. Arreter les services
    ECHO   4. Voir le statut des services
    ECHO   5. Afficher les logs en direct
    ECHO.
    ECHO   --- Taches avancees ---
    ECHO   6. Sauvegarder les donnees
    ECHO   7. Restaurer une sauvegarde
    ECHO   8. Installer les modeles IA
    ECHO   9. Nettoyer completement (DANGER)
    ECHO   10. Nettoyer les reseaux Docker
    ECHO.
    ECHO   0. Quitter
    ECHO.
    set /p "choice=Votre choix: "
    
    IF "%choice%"=="1" GOTO :install_interactive
    IF "%choice%"=="2" GOTO :start_interactive
    IF "%choice%"=="3" GOTO :stop_interactive
    IF "%choice%"=="4" GOTO :status_interactive
    IF "%choice%"=="5" GOTO :logs_interactive
    IF "%choice%"=="6" GOTO :backup_interactive
    IF "%choice%"=="7" GOTO :restore_interactive
    IF "%choice%"=="8" GOTO :models_interactive
    IF "%choice%"=="9" GOTO :cleanup_interactive
    IF "%choice%"=="10" GOTO :network_cleanup_interactive
    IF "%choice%"=="0" GOTO :eof
    
    ECHO Choix invalide.
    pause
    GOTO :main_menu

REM --- Sections interactives (avec pause) ---
:install_interactive
    CALL :install
    pause
    GOTO :main_menu

:start_interactive
    CALL :start production
    pause
    GOTO :main_menu

:stop_interactive
    CALL :stop
    pause
    GOTO :main_menu

:status_interactive
    CALL :status
    pause
    GOTO :main_menu

:logs_interactive
    set /p "service_name=Entrez le nom du service pour voir les logs (laissez vide pour tous): "
    CALL :logs %service_name%
    pause
    GOTO :main_menu

:backup_interactive
    CALL :backup
    pause
    GOTO :main_menu

:restore_interactive
    set /p "backup_path=Entrez le chemin complet du fichier de sauvegarde (.tar.gz): "
    CALL :restore "%backup_path%"
    pause
    GOTO :main_menu

:models_interactive
    CALL :models
    pause
    GOTO :main_menu

:cleanup_interactive
    CALL :cleanup
    pause
    GOTO :main_menu

:network_cleanup_interactive
    CALL :network_cleanup
    pause
    GOTO :main_menu

REM --- Commandes de base ---
:install
    CALL :check_prerequisites
    CALL :setup_directories
    CALL :setup_environment
    CALL :network_cleanup
    CALL :build_images
    CALL :start production
    CALL :install_ollama_models
    ECHO.
    ECHO [SUCCESS] Installation terminee !
    ECHO [INFO]    Accedez a l'application web via: http://localhost
    GOTO :eof

:start
    SET "PROFILE=%~1"
    IF "%PROFILE%"=="" SET "PROFILE=production"
    ECHO [INFO] Demarrage des services AnalyLit avec le profil '%PROFILE%'...
    
    REM Nettoyage préventif des réseaux
    CALL :network_cleanup_silent
    
    docker-compose --profile "%PROFILE%" up -d
    IF %ERRORLEVEL% NEQ 0 (
        ECHO [ERROR] Echec du demarrage des services. Tentative de nettoyage et redemarrage...
        CALL :stop
        CALL :network_cleanup
        timeout /t 5 >nul
        docker-compose --profile "%PROFILE%" up -d
    )
    ECHO [SUCCESS] Services demarres.
    CALL :wait_for_services
    GOTO :eof

:stop
    ECHO [INFO] Arret des services AnalyLit...
    docker-compose down
    ECHO [SUCCESS] Services arretes.
    GOTO :eof

:restart
    CALL :stop
    timeout /t 3 >nul
    CALL :start %1
    GOTO :eof

:status
    ECHO [INFO] Statut des services AnalyLit:
    docker-compose ps
    GOTO :eof

:logs
    ECHO [INFO] Affichage des logs... (Appuyez sur Ctrl+C pour arreter)
    docker-compose logs -f %1
    GOTO :eof

:models
    ECHO [INFO] Installation des modeles IA recommandes...
    docker-compose exec ollama ollama pull llama3:latest
    docker-compose exec ollama ollama pull mistral:7b
    ECHO [SUCCESS] Telechargement des modeles lance.
    GOTO :eof

:backup
    ECHO [INFO] Creation d'une sauvegarde des donnees...
    FOR /f "tokens=2 delims==" %%a in ('wmic OS Get localdatetime /value') do set "dt=%%a"
    SET "TIMESTAMP=%dt:~0,8%_%dt:~8,6%"
    SET "BACKUP_FILE=backups\analylit_backup_%TIMESTAMP%.tar.gz"
    ECHO [INFO] Sauvegarde de la base de donnees Redis...
    docker-compose exec redis redis-cli SAVE
    ECHO [INFO] Creation de l'archive: %BACKUP_FILE%
    docker-compose run --rm --entrypoint /bin/sh backup -c "cd / && tar -czf /backups/backup.tar.gz data redis_data"
    move backups\backup.tar.gz "%BACKUP_FILE%"
    ECHO [SUCCESS] Sauvegarde creee avec succes: %BACKUP_FILE%
    GOTO :eof

:restore
    SET "BACKUP_FILE=%~1"
    IF NOT EXIST "%BACKUP_FILE%" (
        ECHO [ERROR] Fichier de sauvegarde non trouve: '%BACKUP_FILE%'
        GOTO :eof
    )
    set /p "response=La restauration va ecraser les donnees actuelles. Etes-vous sur ? [y/N] "
    IF /I NOT "%response%"=="y" (
        ECHO [INFO] Restauration annulee.
        GOTO :eof
    )
    ECHO [INFO] Arret et suppression des services et volumes existants...
    docker-compose down -v
    ECHO [INFO] Restauration des donnees depuis '%BACKUP_FILE%'...
    copy "%BACKUP_FILE%" backups\restore_temp.tar.gz > nul
    docker-compose run --rm --entrypoint /bin/sh backup -c "tar -xzf /backups/restore_temp.tar.gz -C /"
    del backups\restore_temp.tar.gz
    ECHO [SUCCESS] Donnees restaurees.
    CALL :start production
    ECHO [SUCCESS] Restauration terminee et services redemarres.
    GOTO :eof

:cleanup
    ECHO [WARNING] ATTENTION: Cette action va supprimer TOUTES les donnees.
    set /p "response=Action irreversible. Etes-vous sur ? [y/N] "
    IF /I "%response%"=="y" (
        ECHO [INFO] Nettoyage complet en cours...
        docker-compose down -v --rmi all
        CALL :network_cleanup
        ECHO [SUCCESS] Nettoyage termine.
    ) ELSE (
        ECHO [INFO] Operation annulee.
    )
    GOTO :eof

:network_cleanup
    ECHO [INFO] Nettoyage des reseaux Docker orphelins...
    docker network prune -f
    ECHO [SUCCESS] Reseaux Docker nettoyes.
    GOTO :eof

:network_cleanup_silent
    docker network prune -f >nul 2>&1
    GOTO :eof

REM --- Fonctions utilitaires ---
:check_prerequisites
    ECHO [INFO] Verification des prerequis...
    docker --version >nul 2>&1 || (ECHO [ERROR] Docker n'est pas installe. && EXIT /B 1)
    docker-compose --version >nul 2>&1 || (ECHO [ERROR] Docker Compose n'est pas installe. && EXIT /B 1)
    docker info >nul 2>&1 || (ECHO [ERROR] Le service Docker ne semble pas etre en cours d'execution. && EXIT /B 1)
    ECHO [SUCCESS] Prerequis verifies.
    GOTO :eof

:setup_directories
    ECHO [INFO] Creation de la structure des dossiers...
    IF NOT EXIST data mkdir data
    IF NOT EXIST logs mkdir logs
    IF NOT EXIST ollama_models mkdir ollama_models
    IF NOT EXIST static mkdir static
    IF NOT EXIST backups mkdir backups
    ECHO [SUCCESS] Structure des dossiers creee.
    GOTO :eof

:setup_environment
    ECHO [INFO] Configuration de l'environnement...
    SET "ENV_FILE=.env"
    IF NOT EXIST "%ENV_FILE%" (
        ECHO [INFO] Creation du fichier .env avec les valeurs par defaut...
        (
            ECHO # AnalyLit V%VERSION% - Configuration Environnement
            ECHO FLASK_ENV=production
            ECHO SECRET_KEY=change_this_insecure_secret_key_please
            ECHO DATABASE_URL=sqlite:///app/projects/database.db
            ECHO REDIS_URL=redis://redis:6379/0
            ECHO OLLAMA_BASE_URL=http://ollama:11434
            ECHO LOG_LEVEL=INFO
        ) > %ENV_FILE%
        ECHO [SUCCESS] Fichier .env cree.
    ) ELSE (
        ECHO [WARNING] Le fichier .env existant est conserve.
    )
    GOTO :eof

:build_images
    ECHO [INFO] Construction des images Docker (cela peut prendre plusieurs minutes)...
    docker-compose build --no-cache
    ECHO [SUCCESS] Images Docker construites.
    GOTO :eof

:wait_for_services
    ECHO [INFO] Attente de la disponibilite des services...
    ECHO [INFO] Attente du service backend...
    
    REM Vérification avec PowerShell au lieu de curl
    FOR /L %%i IN (1,1,30) DO (
        powershell -Command "try { Invoke-WebRequest -Uri 'http://localhost:5001/api/health' -UseBasicParsing -TimeoutSec 5 | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
        IF %ERRORLEVEL% EQU 0 (
            ECHO [SUCCESS] Service backend ^(web^) disponible.
            GOTO :backend_ok
        )
        timeout /t 3 >nul
    )
    ECHO [ERROR] Le service backend n'a pas pu demarrer. Consultez les logs: deploy.bat logs web
    EXIT /B 1
    
    :backend_ok
    docker-compose ps | findstr "analylit-nginx" >nul 2>&1
    IF %ERRORLEVEL% EQU 0 (
        ECHO [INFO] Attente du serveur Nginx...
        FOR /L %%j IN (1,1,10) DO (
            powershell -Command "try { Invoke-WebRequest -Uri 'http://localhost/api/health' -UseBasicParsing -TimeoutSec 5 | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
            IF %ERRORLEVEL% EQU 0 (
                ECHO [SUCCESS] Serveur Nginx disponible.
                GOTO :nginx_ok
            )
            timeout /t 2 >nul
        )
        ECHO [ERROR] Le serveur Nginx n'a pas pu demarrer correctement. Consultez les logs: deploy.bat logs nginx
        EXIT /B 1
    )
    
    :nginx_ok
    ECHO [SUCCESS] Tous les services sont operationnels.
    GOTO :eof

:install_ollama_models
    ECHO [INFO] Installation des modeles IA recommandes...
    docker-compose exec ollama ollama pull llama3:latest
    docker-compose exec ollama ollama pull mistral:7b
    ECHO [SUCCESS] Telechargement des modeles lance.
    GOTO :eof

endlocal