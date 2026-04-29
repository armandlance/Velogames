import os
from webscrapping.TourScraper import TourScraper, RANKING_TYPES

def main():
    base_folder = "data/stages"
    os.makedirs(base_folder, exist_ok=True)

    for stage in range(1, 22):
        print(f"Scraping de l'étape {stage}...")
        
        try:
            scraper = TourScraper(etape=stage)

            for ranking_type in RANKING_TYPES:
                path_folder = base_folder + f"/{ranking_type}"
                os.makedirs(path_folder, exist_ok=True)
                df = scraper.get(ranking_type)

                if df is not None:
                    filename = f"stage_{stage}_{ranking_type}.csv"
                    filepath = os.path.join(path_folder, filename)
                    df.to_csv(filepath, index=False)
                    print(f"  - {ranking_type} sauvegardé dans {filename}")
                else:
                    print(f"  - Aucun classement trouvé pour {ranking_type} à l'étape {stage}")

        except Exception as e:
            print(f"Erreur lors du scraping de l'étape {stage}: {e}")
            continue

if __name__ == "__main__":
    main()