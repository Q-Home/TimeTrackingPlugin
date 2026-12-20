# Q-Time HTTPS voor Q-Central · 1.3.11

Deze release levert de gateway mee. Een gewone update opent geen poort op een installatie waar de beheerder HTTPS nog niet heeft ingeschakeld. Een bestaande handmatige proxy blijft ongemoeid. Gebruik geen tweede listener op hetzelfde IP en poort 8443.

## Eenmalig inschakelen

1. Controleer op de Q-Central-host via ip route get <ZeroTier-IP-van-de-box> het bronadres achter src. Controleer dat de API-container dezelfde bron gebruikt. Gebruik uitsluitend het ZeroTier-adres van de server. Gebruik geen openbaar IP, gatewayadres of het adres van de Q-Box zelf.
2. Controleer op de Q-Box de geïnstalleerde versie, de actieve ZeroTier-verbinding en of TCP 8443 vrij is. De actuele Q-Time-webapp moet draaien op één eigen Docker-netwerk. Het pad hieronder gaat uit van de standaard pluginmap.
3. Voer als root uit met het echte bronadres. Het onderstaande adres is een voorbeeld.

```bash
cd /opt/loxberry/bin/plugins/timetrackingplugin/host
python3 qtime_https.py enable 10.44.0.2
python3 qtime_https.py status
python3 qtime_https.py ca
```

Voeg bij meerdere overlappende netwerken --network met de 16 hexadecimale tekens van het juiste netwerk toe. De gateway kiest precies één actief lokaal ZeroTier-adres op hetzelfde subnet. Alleen de opgegeven bron wordt door Caddy toegelaten. De bestaande webapp blijft op de lokale poort werken. De gateway gebruikt de Docker-naam webapp op het bestaande applicatienetwerk. Voor de eerste start is toegang tot de officiële Caddy-image vereist.

4. Breng uitsluitend de PEM-uitvoer van ca via een vertrouwd kanaal naar Q-Central. Controleer het certificaat en volg de registratie in Q-Central docs/QTIME.md met poort 8443. Kopieer nooit de inhoud van de volledige datamap of privésleutels. De persoonlijke adminmapping en lokale sleutels voor SSO en telling blijven aparte instellingen.
5. Test in Q-Portal met Verbinding testen en open daarna de tijdsregistratie. Controleer bij HTTP 403 welk bronadres de API-container werkelijk gebruikt. Houd de firewall beperkt tot Q-Central. Het bestaande HTTP-verkeer op poort 80 wordt door deze release niet afgeschermd.

## Beheer

Het afzonderlijke Compose-project timetracking-tls bewaart de configuratie en CA in /var/lib/qtime-https met beperkte toegangsrechten. Maak een beveiligde back-up. Caddy vernieuwt het servercertificaat. De plugin hercontroleert bij volgende updates de netwerkkeuze en herstart de ingeschakelde gateway. Bij IP-wijziging of na een storing bij het opstarten kan je dit gericht uitvoeren met python3 qtime_https.py refresh. Een gewijzigd bronadres vereist opnieuw enable. Controleer ook de nieuwe IP-toewijzing in Q-Central.

Bij een fout controleer je de logging via docker compose -p timetracking-tls -f /var/lib/qtime-https/compose.json logs --tail=40. Voor uitschakelen, verwijderen of terugdraaien van de plugin voer je vooraf python3 qtime_https.py disable uit. Dit stopt alleen de gateway en behoudt de CA. Er worden geen MongoDB-volumes verwijderd.
