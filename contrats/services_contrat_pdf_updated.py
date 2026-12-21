#!/usr/bin/env python
"""
Service de génération PDF pour les contrats avec templates mis à jour
"""

import logging
from datetime import datetime
from decimal import Decimal
from django.utils import timezone
from django.template.loader import render_to_string
from django.http import HttpResponse
from io import BytesIO

from core.models import ConfigurationEntreprise
from .models import Contrat

logger = logging.getLogger(__name__)


_UNITES = [
    "zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf",
    "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize",
    "dix-sept", "dix-huit", "dix-neuf",
]
_DIZAINES = {2: "vingt", 3: "trente", 4: "quarante", 5: "cinquante", 6: "soixante"}


def _moins_de_cent(n):
    if n < 20:
        return _UNITES[n]
    dizaine, unite = divmod(n, 10)
    if dizaine in (7, 9):
        base = "soixante" if dizaine == 7 else "quatre-vingt"
        reste = 10 + unite
        if dizaine == 7 and unite == 1:
            return "soixante et onze"
        return f"{base}-{_UNITES[reste]}"
    if dizaine == 8:
        return "quatre-vingts" if unite == 0 else f"quatre-vingt-{_UNITES[unite]}"
    base = _DIZAINES[dizaine]
    if unite == 0:
        return base
    if unite == 1:
        return f"{base} et un"
    return f"{base}-{_UNITES[unite]}"


def _moins_de_mille(n):
    centaine, reste = divmod(n, 100)
    if centaine == 0:
        return _moins_de_cent(reste)
    if centaine == 1:
        prefixe = "cent"
    else:
        prefixe = f"{_UNITES[centaine]} cent" + ("s" if reste == 0 else "")
    return prefixe if reste == 0 else f"{prefixe} {_moins_de_cent(reste)}"


def montant_en_lettres(nombre):
    """Écrit un entier positif en toutes lettres, en français (ex : 125000 -> cent vingt-cinq mille)."""
    nombre = int(nombre or 0)
    if nombre == 0:
        return "zéro"
    parties = []
    milliards, nombre = divmod(nombre, 1_000_000_000)
    millions, nombre = divmod(nombre, 1_000_000)
    milliers, unites = divmod(nombre, 1000)
    if milliards:
        texte = _moins_de_mille(milliards).replace("cents", "cent")
        parties.append(f"{texte} milliard" + ("s" if milliards > 1 else ""))
    if millions:
        texte = _moins_de_mille(millions).replace("cents", "cent")
        parties.append(f"{texte} million" + ("s" if millions > 1 else ""))
    if milliers:
        if milliers == 1:
            parties.append("mille")
        else:
            # "deux cent mille", "quatre-vingt mille" : pas de pluriel devant mille
            texte = _moins_de_mille(milliers).replace("cents", "cent").replace("quatre-vingts", "quatre-vingt")
            parties.append(f"{texte} mille")
    if unites:
        parties.append(_moins_de_mille(unites))
    return " ".join(parties)


def formater_montant(nombre):
    """Formate un montant avec des espaces comme séparateur de milliers (ex : 125 000)."""
    return f"{int(nombre or 0):,}".replace(",", " ")


def nombre_avec_chiffres(nombre):
    """Ex : 3 -> 'trois (03)', 12 -> 'douze (12)'."""
    nombre = int(nombre or 0)
    return f"{montant_en_lettres(nombre)} ({nombre:02d})"



class ContratPDFServiceUpdated:
    """Service pour la génération de PDF de contrats avec templates mis à jour."""
    
    def __init__(self, contrat):
        self.contrat = contrat
        self.logger = logger
    
    def generate_contrat_pdf(self, use_cache=False, user=None):
        """
        Génère un PDF de contrat avec le template mis à jour.
        
        Returns:
            BytesIO: PDF généré
        """
        try:
            # Récupérer la configuration de l'entreprise
            config = ConfigurationEntreprise.get_configuration_active()
            
            # Préparer les données pour le template
            donnees_contrat = self._preparer_donnees_contrat()
            
            # Convertir l'image en base64
            import os
            import base64
            from django.conf import settings
            
            image_path = os.path.join(settings.STATIC_ROOT, 'images', 'enteteEnImage.png')
            if not os.path.exists(image_path):
                image_path = os.path.join(settings.BASE_DIR, 'static', 'images', 'enteteEnImage.png')
            
            image_base64 = ""
            if os.path.exists(image_path):
                with open(image_path, 'rb') as img_file:
                    image_data = base64.b64encode(img_file.read()).decode('utf-8')
                    image_base64 = f"data:image/png;base64,{image_data}"
            
            # Générer le HTML avec le template
            html_content = render_to_string(
                'contrats/contrat_pdf_updated.html',
                {
                    'contrat': self.contrat,
                    'donnees': donnees_contrat,
                    'config': config,
                    'image_base64': image_base64,
                    'date_generation': timezone.now(),
                    'user': user,  # Ajouter l'utilisateur au contexte
                }
            )
            
            # Générer le PDF avec xhtml2pdf
            from xhtml2pdf import pisa
            pdf_buffer = BytesIO()
            pisa_status = pisa.CreatePDF(html_content, dest=pdf_buffer)
            
            if pisa_status.err:
                self.logger.error("Erreur lors de la génération PDF: %s", pisa_status.err)
                raise Exception(f"Erreur lors de la génération PDF: {pisa_status.err}")
            
            return pdf_buffer
            
        except Exception as e:
            self.logger.error("Erreur lors de la génération PDF du contrat: %s", str(e))
            raise
    
    def generate_etat_lieux_pdf(self):
        """
        Génère un PDF d'état des lieux.
        
        Returns:
            BytesIO: PDF généré
        """
        try:
            # Récupérer la configuration de l'entreprise
            config = ConfigurationEntreprise.get_configuration_active()
            
            # Générer le HTML avec le template
            html_content = render_to_string(
                'contrats/etat_lieux_pdf.html',
                {
                    'contrat': self.contrat,
                    'config': config,
                    'date_generation': timezone.now(),
                }
            )
            
            # Générer le PDF avec xhtml2pdf
            from xhtml2pdf import pisa
            pdf_buffer = BytesIO()
            pisa_status = pisa.CreatePDF(html_content, dest=pdf_buffer)
            
            if pisa_status.err:
                self.logger.error("Erreur lors de la génération PDF état des lieux: %s", pisa_status.err)
                raise Exception(f"Erreur lors de la génération PDF: {pisa_status.err}")
            
            return pdf_buffer
            
        except Exception as e:
            self.logger.error("Erreur lors de la génération PDF état des lieux: %s", str(e))
            raise
    
    def generate_garantie_pdf(self):
        """
        Génère un PDF de garantie.
        
        Returns:
            BytesIO: PDF généré
        """
        try:
            # Récupérer la configuration de l'entreprise
            config = ConfigurationEntreprise.get_configuration_active()
            
            # Générer le HTML avec le template
            html_content = render_to_string(
                'contrats/garantie_pdf.html',
                {
                    'contrat': self.contrat,
                    'config': config,
                    'date_generation': timezone.now(),
                }
            )
            
            # Générer le PDF avec xhtml2pdf
            from xhtml2pdf import pisa
            pdf_buffer = BytesIO()
            pisa_status = pisa.CreatePDF(html_content, dest=pdf_buffer)
            
            if pisa_status.err:
                self.logger.error("Erreur lors de la génération PDF garantie: %s", pisa_status.err)
                raise Exception(f"Erreur lors de la génération PDF: {pisa_status.err}")
            
            return pdf_buffer
            
        except Exception as e:
            self.logger.error("Erreur lors de la génération PDF garantie: %s", str(e))
            raise
    
    def _preparer_donnees_contrat(self):
        """Prépare les données du contrat pour le template (modèle KBIS SARL en 13 articles)."""
        contrat = self.contrat
        locataire = contrat.locataire
        propriete = contrat.propriete

        loyer_numerique = int(self._get_numeric_value(contrat.loyer_mensuel))
        nombre_mois_caution = 3  # Article 4 : trois (03) mois de loyer
        depot_numerique = loyer_numerique * nombre_mois_caution
        montant_garantie_max = loyer_numerique * 6
        duree_mois = contrat.duree_contrat_mois or 3

        donnees = {
            # Montants (conservés pour compatibilité avec les autres documents)
            'loyer_mensuel_numerique': str(loyer_numerique),
            'loyer_mensuel_texte': self._nombre_en_lettres(loyer_numerique),
            'depot_garantie_numerique': str(depot_numerique),
            'depot_garantie_texte': self._nombre_en_lettres(depot_numerique),
            'montant_garantie_max': str(montant_garantie_max),
            'montant_garantie_max_texte': self._nombre_en_lettres(montant_garantie_max),
            'nombre_mois_caution': nombre_mois_caution,
            'mois_debut_paiement': self._get_mois_debut_paiement(),

            # Article 3 : loyer
            'loyer_lettres': montant_en_lettres(loyer_numerique).capitalize(),
            'loyer_chiffres': formater_montant(loyer_numerique),

            # Article 4 : dépôt de garantie
            'mois_caution_texte': nombre_avec_chiffres(nombre_mois_caution),

            # Article 2 : durée
            'duree_texte': nombre_avec_chiffres(duree_mois),
            'date_debut': contrat.date_debut,

            # Le preneur
            'preneur_civilite': self._civilite_preneur(locataire),
            'preneur_nom': self._nom_complet(locataire.nom, locataire.prenom),
            'preneur_cnib': (locataire.numero_cnib or '').strip(),
            'preneur_profession': (locataire.profession or '').strip(),
            'preneur_adresse': (locataire.adresse or locataire.ville or '').strip(),
            'preneur_telephone': (locataire.telephone or locataire.telephone_mobile or '').strip(),

            # Article 1 : objet
            'logement_designation': self._designation_logement(),
            'logement_ville': (propriete.ville or 'Ouagadougou').strip(),
            'logement_quartier': (propriete.quartier or contrat.secteur or '').strip(),
            'logement_usage': contrat.get_usage_logement_display(),

            # Article 9 : personne à contacter
            'contact_nom': (contrat.contact_nom or '').strip(),
            'contact_lien': (contrat.contact_lien or '').strip(),
            'contact_telephone': (contrat.contact_telephone or '').strip(),
            'contact_ville': (contrat.contact_ville or '').strip(),
        }

        return donnees

    @staticmethod
    def _nom_complet(nom, prenom):
        return ' '.join(part.strip() for part in (nom or '', prenom or '') if part and part.strip()).upper()

    @staticmethod
    def _civilite_preneur(locataire):
        """Civilité abrégée telle qu'écrite dans le contrat (Mr, Mme, Mlle, La société)."""
        if getattr(locataire, 'type_personne', '') == 'societe' or locataire.civilite == 'Societe':
            return 'La société'
        return {'M': 'Mr', 'Mme': 'Mme', 'Mlle': 'Mlle'}.get(locataire.civilite or '', 'Mr/Mme')

    def _designation_logement(self):
        """Désignation du logement : saisie manuelle, sinon type de l'unité ou du bien."""
        contrat = self.contrat
        if contrat.designation_logement:
            return contrat.designation_logement.strip()
        unite = getattr(contrat, 'unite_locative', None)
        if unite:
            return unite.get_type_unite_display()
        type_bien = getattr(contrat.propriete, 'type_bien', None)
        if type_bien and type_bien.nom:
            return type_bien.nom
        return contrat.propriete.titre or ''

    def _get_numeric_value(self, value_str):
        """Convertit une chaîne en valeur numérique."""
        if not value_str:
            return 0
        try:
            # Nettoyer la chaîne (enlever les espaces, virgules, etc.)
            cleaned = str(value_str).replace(' ', '').replace(',', '').replace('F', '').replace('CFA', '')
            return float(cleaned) if cleaned else 0
        except (ValueError, TypeError):
            return 0
    
    def _nombre_en_lettres(self, nombre):
        """Convertit un nombre en lettres, en majuscules (ex : CENT VINGT-CINQ MILLE)."""
        return montant_en_lettres(nombre).upper()

    def _calculer_mois_caution(self, depot, loyer):
        """Calcule le nombre de mois de caution."""
        if loyer == 0:
            return "Zéro"
        
        mois = int(depot / loyer)
        if mois == 1:
            return "Un (01)"
        elif mois == 2:
            return "Deux (02)"
        elif mois == 3:
            return "Trois (03)"
        elif mois == 6:
            return "Six (06)"
        else:
            return f"{self._nombre_en_lettres(mois)} ({mois:02d})"
    
    def _get_mois_debut_paiement(self):
        """Récupère le mois de début de paiement."""
        if self.contrat.mois_debut_paiement:
            return self.contrat.mois_debut_paiement.upper()
        
        # Utiliser le mois suivant la date de signature (gère correctement le passage d'année)
        from dateutil.relativedelta import relativedelta
        date_signature = self.contrat.date_signature
        mois_suivant_date = date_signature + relativedelta(months=1)
        mois_suivant = mois_suivant_date.month
        
        mois_noms = {
            1: "JANVIER", 2: "FÉVRIER", 3: "MARS", 4: "AVRIL",
            5: "MAI", 6: "JUIN", 7: "JUILLET", 8: "AOÛT",
            9: "SEPTEMBRE", 10: "OCTOBRE", 11: "NOVEMBRE", 12: "DÉCEMBRE"
        }
        
        return mois_noms.get(mois_suivant, "AOÛT")
    
    def auto_remplir_champs_contrat(self):
        """Remplit automatiquement les champs du contrat avec les valeurs par défaut."""
        # Remplir les informations financières
        loyer_numerique = self._get_numeric_value(self.contrat.loyer_mensuel)
        depot_numerique = self._get_numeric_value(self.contrat.depot_garantie)
        
        if not self.contrat.loyer_mensuel_numerique:
            self.contrat.loyer_mensuel_numerique = str(int(loyer_numerique))
        
        if not self.contrat.loyer_mensuel_texte:
            self.contrat.loyer_mensuel_texte = self._nombre_en_lettres(int(loyer_numerique))
        
        if not self.contrat.depot_garantie_numerique:
            self.contrat.depot_garantie_numerique = str(int(depot_numerique))
        
        if not self.contrat.depot_garantie_texte:
            self.contrat.depot_garantie_texte = self._nombre_en_lettres(int(depot_numerique))
        
        if not self.contrat.nombre_mois_caution:
            self.contrat.nombre_mois_caution = self._calculer_mois_caution(depot_numerique, loyer_numerique)
        
        # Calculer le montant maximum de garantie
        montant_garantie_max = loyer_numerique * 6
        if not self.contrat.montant_garantie_max:
            self.contrat.montant_garantie_max = str(int(montant_garantie_max))
        
        if not self.contrat.montant_garantie_max_texte:
            self.contrat.montant_garantie_max_texte = self._nombre_en_lettres(int(montant_garantie_max))
        
        # Remplir le mois de début de paiement
        if not self.contrat.mois_debut_paiement:
            self.contrat.mois_debut_paiement = self._get_mois_debut_paiement()
        
        # Remplir les informations de la propriété
        if not self.contrat.numero_maison:
            self.contrat.numero_maison = f"E-{self.contrat.id % 1000:03d}"
        
        if not self.contrat.secteur:
            self.contrat.secteur = self.contrat.propriete.ville or "Ouagadougou"
        
        # Sauvegarder les modifications
        self.contrat.save()
        
        return self.contrat


